"""BE-014-a : suppression du compte, rotation des clés, admin, migrations et concurrence."""

import io
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from django.core.management import CommandError, call_command
from django.db import IntegrityError, connection, connections, transaction
from django.db.migrations.executor import MigrationExecutor
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts import services
from apps.accounts.models import EmailChange, User
from apps.core.crypto import blind_index
from apps.core.redis_client import get_redis

from .email_helpers import (
    EMAIL,
    VERIFY_EMAIL_URL,
    give_email,
    link,
    member,
    post,
    sign_in,
)

pytestmark = pytest.mark.django_db


def raw_email_columns(user):
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT email, email_hash, email_verified_at FROM accounts_user WHERE id = %s",
            [user.pk],
        )
        return cursor.fetchone()


def test_account_deletion_erases_the_address_everywhere(api_client, email_outbox):
    user = give_email(member())
    EmailChange.objects.create(user=user, kind="changed", previous_email="ancienne@example.com")
    link(sign_in(api_client, user), "mariama@example.org")
    services.anonymize_account(user)
    assert raw_email_columns(user) == (None, None, None)
    assert not EmailChange.objects.exists()
    assert get_redis().keys(f"otp:code:account:{user.pk}:*") == []
    # L'adresse redevient libre.
    give_email(member())


def test_database_refuses_two_accounts_with_one_address():
    give_email(member())
    with pytest.raises(IntegrityError), transaction.atomic():
        give_email(member())


def test_database_refuses_an_unverified_address():
    user = member()
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.filter(pk=user.pk).update(email=EMAIL)


def test_encrypted_columns_cannot_be_searched():
    from django.core.exceptions import FieldError

    with pytest.raises(FieldError):
        User.objects.filter(email=EMAIL).exists()


def test_key_rotation_reencrypts_addresses(settings):
    user = give_email(member())
    EmailChange.objects.create(user=user, kind="removed", previous_email=EMAIL)
    before = raw_email_columns(user)[0]
    settings.FIELD_ENCRYPTION_KEYS = list(reversed(settings.FIELD_ENCRYPTION_KEYS))
    out = io.StringIO()
    call_command("rotate_encryption_keys", stdout=out)
    settings.FIELD_ENCRYPTION_KEYS = settings.FIELD_ENCRYPTION_KEYS[:1]
    assert raw_email_columns(user)[0] != before
    assert User.objects.get(pk=user.pk).email == EMAIL
    assert EmailChange.objects.get().previous_email == EMAIL
    assert "accounts.User.email" in out.getvalue()
    assert "awa" not in out.getvalue()


def test_blind_index_rotation_rebuilds_address_hashes(settings):
    user = give_email(member(), "Awa@example.com")
    gone = member()
    settings.BLIND_INDEX_KEY = "autre-cle-d-empreinte-de-test-0123456789abcdef"
    out = io.StringIO()
    call_command("rebuild_phone_hashes", "--dry-run", stdout=out)
    assert raw_email_columns(user)[1] != blind_index("email:awa@example.com")
    call_command("rebuild_phone_hashes", stdout=out)
    assert raw_email_columns(user)[1] == blind_index("email:awa@example.com")
    assert raw_email_columns(gone) == (None, None, None)
    assert "accounts.User.email_hash" in out.getvalue()
    assert "Awa" not in out.getvalue()


def test_blind_index_rotation_reports_an_address_collision(settings):
    first = give_email(member())
    settings.BLIND_INDEX_KEY = "autre-cle-d-empreinte-de-test-0123456789abcdef"
    second = give_email(member())  # même boîte, empreinte de la nouvelle clé
    with pytest.raises(CommandError):
        call_command("rebuild_phone_hashes", stdout=io.StringIO())
    assert raw_email_columns(first)[1] != raw_email_columns(second)[1]


def test_admin_shows_no_address(client):
    user = give_email(member())
    admin = User.objects.create_superuser("+224622000777", "un-mot-de-passe-de-test")
    client.force_login(admin)
    for url in (
        reverse("admin:accounts_user_change", args=[user.pk]),
        reverse("admin:accounts_user_changelist"),
        reverse("admin:accounts_user_history", args=[user.pk]),
    ):
        content = client.get(url).content.decode()
        assert EMAIL not in content and user.email_hash not in content


def test_saving_the_account_in_the_admin_keeps_the_address(client):
    user = give_email(member())
    admin = User.objects.create_superuser("+224622000777", "un-mot-de-passe-de-test")
    client.force_login(admin)
    url = reverse("admin:accounts_user_change", args=[user.pk])
    assert client.get(url).status_code == 200
    saved = User.objects.get(pk=user.pk)
    assert saved.email == EMAIL


@pytest.mark.django_db(transaction=True)
def test_two_accounts_verifying_one_address_at_once(email_outbox):
    proofs = []
    for index in range(2):
        user = member()
        client = sign_in(APIClient(), user)
        proofs.append((client, link(client), user))
    barrier = threading.Barrier(2)

    def verify(item):
        client, proof, _ = item
        barrier.wait()
        try:
            return post(client, VERIFY_EMAIL_URL, proof).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = sorted(pool.map(verify, proofs))
    assert statuses == [200, 400]
    assert User.objects.filter(email_hash__isnull=False).count() == 1


@pytest.mark.django_db(transaction=True)
def test_migrations_are_reversible():
    executor = MigrationExecutor(connection)
    latest = [node for node in executor.loader.graph.leaf_nodes() if node[0] == "accounts"]
    try:
        executor.migrate([("accounts", "0013_legal_acceptance_append_only")])
        with connection.cursor() as cursor:
            columns = {
                c.name
                for c in connection.introspection.get_table_description(cursor, "accounts_user")
            }
        assert not {"email", "email_hash", "email_verified_at"} & columns
    finally:
        MigrationExecutor(connection).migrate(latest)
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT i.indisvalid, i.indisunique FROM pg_index i "
            "JOIN pg_class c ON c.oid = i.indexrelid WHERE c.relname = 'uniq_user_email_hash'"
        )
        assert cursor.fetchone() == (True, True)
