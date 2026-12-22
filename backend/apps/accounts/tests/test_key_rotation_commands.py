"""BE-010-a (MAJEUR 2) : commandes de rotation des clés de chiffrement et des empreintes."""

from io import StringIO

import pytest
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.db import connection
from django.test import override_settings

from apps.accounts.services import anonymize_account
from apps.core import crypto

User = get_user_model()
KEY_NEW = "gxrjb9tbgwqnNhy8kCfmxc9STGsi84WN-0eg3bPWwBw="
KEY_OLD = "_BMkkraqkeVeVP3U1b4l2qjJwX5ZWaadcj_ti5VJbKM="
PHONES = ["622 12 34 56", "622 12 34 57", "655 00 00 01"]
DIGITS = ("622123456", "622123457", "655000001")
OLD_BLIND = "old-blind-index-key-0123456789abcdef-aaaa"
NEW_BLIND = "new-blind-index-key-0123456789abcdef-bbbb"


def run(name, *args):
    out = StringIO()
    call_command(name, *args, stdout=out, stderr=out)
    return out.getvalue()


def raw(user_id):
    with connection.cursor() as cursor:
        cursor.execute("SELECT phone, phone_hash FROM accounts_user WHERE id = %s", [user_id])
        return cursor.fetchone()


@pytest.fixture
def users_with_old_key():
    with override_settings(FIELD_ENCRYPTION_KEYS=[KEY_OLD]):
        return [User.objects.create_user(p) for p in PHONES]


# ------------------------------------------------------------------ rotation du chiffrement
@pytest.mark.django_db
def test_rotation_makes_data_readable_with_the_new_key_only(users_with_old_key):
    with override_settings(FIELD_ENCRYPTION_KEYS=[KEY_NEW, KEY_OLD]):
        run("rotate_encryption_keys")
    with override_settings(FIELD_ENCRYPTION_KEYS=[KEY_NEW]):
        phones = sorted(u.phone for u in User.objects.all())
    assert phones == sorted("+224" + d for d in DIGITS)


@pytest.mark.django_db
def test_rotation_is_idempotent(users_with_old_key):
    with override_settings(FIELD_ENCRYPTION_KEYS=[KEY_NEW, KEY_OLD]):
        first = run("rotate_encryption_keys")
        snapshot = [raw(u.pk) for u in users_with_old_key]
        second = run("rotate_encryption_keys")
        assert [raw(u.pk) for u in users_with_old_key] == snapshot
    assert "rechiffrés : 3" in first
    assert "rechiffrés : 0" in second
    assert "déjà à jour : 3" in second


@pytest.mark.django_db
def test_rotation_dry_run_writes_nothing(users_with_old_key):
    before = [raw(u.pk) for u in users_with_old_key]
    with override_settings(FIELD_ENCRYPTION_KEYS=[KEY_NEW, KEY_OLD]):
        out = run("rotate_encryption_keys", "--dry-run")
    assert [raw(u.pk) for u in users_with_old_key] == before
    assert "simulation" in out.lower()
    assert "à rechiffrer : 3" in out


@pytest.mark.django_db
def test_rotation_output_has_no_personal_data(users_with_old_key):
    with override_settings(FIELD_ENCRYPTION_KEYS=[KEY_NEW, KEY_OLD]):
        out = run("rotate_encryption_keys") + run("rotate_encryption_keys", "--dry-run")
    for digits in DIGITS:
        assert digits not in out
    assert "gAAAA" not in out and KEY_NEW not in out and KEY_OLD not in out


@pytest.mark.django_db
def test_rotation_works_in_small_batches(users_with_old_key):
    with override_settings(FIELD_ENCRYPTION_KEYS=[KEY_NEW, KEY_OLD]):
        out = run("rotate_encryption_keys", "--batch-size", "1")
    assert "rechiffrés : 3" in out
    with override_settings(FIELD_ENCRYPTION_KEYS=[KEY_NEW]):
        assert all(u.phone for u in User.objects.all())


@pytest.mark.django_db
def test_rotation_skips_anonymized_accounts_without_phone():
    anonymize_account(User.objects.create_user(PHONES[0]))
    out = run("rotate_encryption_keys")
    assert "analysés : 0" in out


@pytest.mark.django_db
def test_rotation_reports_unreadable_rows_and_fails(users_with_old_key):
    victim = users_with_old_key[0]
    with connection.cursor() as cursor:
        cursor.execute("UPDATE accounts_user SET phone = 'garbage' WHERE id = %s", [victim.pk])
    out = StringIO()
    with (
        override_settings(FIELD_ENCRYPTION_KEYS=[KEY_NEW, KEY_OLD]),
        pytest.raises(CommandError, match="illisible"),
    ):
        call_command("rotate_encryption_keys", stdout=out)
    assert "illisibles : 1" in out.getvalue()
    assert "rechiffrés : 2" in out.getvalue()
    assert raw(victim.pk)[0] == "garbage"


@pytest.mark.django_db
def test_rotation_refuses_batch_size_below_one():
    with pytest.raises(CommandError):
        run("rotate_encryption_keys", "--batch-size", "0")


@pytest.mark.django_db
def test_rotation_with_a_single_key_is_a_noop(users_with_old_key):
    with override_settings(FIELD_ENCRYPTION_KEYS=[KEY_OLD]):
        out = run("rotate_encryption_keys")
    assert "déjà à jour : 3" in out


# ------------------------------------------------------------ recalcul des empreintes
@pytest.fixture
def users_with_old_blind_key():
    with override_settings(BLIND_INDEX_KEY=OLD_BLIND):
        return [User.objects.create_user(p) for p in PHONES]


@pytest.mark.django_db
def test_rebuild_makes_phone_lookup_work_with_the_new_key(users_with_old_blind_key, monkeypatch):
    monkeypatch.setenv("OLD_BLIND_INDEX_KEY", OLD_BLIND)
    with override_settings(BLIND_INDEX_KEY=NEW_BLIND):
        with pytest.raises(User.DoesNotExist):
            User.objects.get_by_natural_key(PHONES[0])
        run("rebuild_phone_hashes")
        assert User.objects.get_by_natural_key(PHONES[0]).pk == users_with_old_blind_key[0].pk
        with pytest.raises(Exception, match="existe déjà"):
            User.objects.create_user(PHONES[0])


@pytest.mark.django_db
def test_rebuild_is_idempotent(users_with_old_blind_key):
    with override_settings(BLIND_INDEX_KEY=NEW_BLIND):
        run("rebuild_phone_hashes")
        snapshot = [raw(u.pk) for u in users_with_old_blind_key]
        out = run("rebuild_phone_hashes")
    assert [raw(u.pk) for u in users_with_old_blind_key] == snapshot
    assert "recalculées : 0" in out and "déjà à jour : 3" in out


@pytest.mark.django_db
def test_rebuild_dry_run_writes_nothing(users_with_old_blind_key):
    before = [raw(u.pk) for u in users_with_old_blind_key]
    with override_settings(BLIND_INDEX_KEY=NEW_BLIND):
        out = run("rebuild_phone_hashes", "--dry-run")
    assert [raw(u.pk) for u in users_with_old_blind_key] == before
    assert "à recalculer : 3" in out and "simulation" in out.lower()


@pytest.mark.django_db
def test_rebuild_output_has_no_personal_data_nor_keys(users_with_old_blind_key, monkeypatch):
    monkeypatch.setenv("OLD_BLIND_INDEX_KEY", OLD_BLIND)
    with override_settings(BLIND_INDEX_KEY=NEW_BLIND):
        out = run("rebuild_phone_hashes", "--dry-run") + run("rebuild_phone_hashes")
    for digits in DIGITS:
        assert digits not in out
    assert OLD_BLIND not in out and NEW_BLIND not in out


@pytest.mark.django_db
def test_rebuild_with_old_key_flags_rows_matching_neither_key(
    users_with_old_blind_key, monkeypatch
):
    monkeypatch.setenv("OLD_BLIND_INDEX_KEY", OLD_BLIND)
    with connection.cursor() as cursor:
        cursor.execute(
            "UPDATE accounts_user SET phone_hash = %s WHERE id = %s",
            ["f" * 64, users_with_old_blind_key[0].pk],
        )
    with override_settings(BLIND_INDEX_KEY=NEW_BLIND):
        out = run("rebuild_phone_hashes")
    assert "inattendues : 1" in out
    assert "recalculées : 3" in out


@pytest.mark.django_db
def test_rebuild_old_key_cannot_be_given_on_the_command_line():
    with pytest.raises(CommandError):
        run("rebuild_phone_hashes", "--old-key", OLD_BLIND)


@pytest.mark.django_db
def test_rebuild_rejects_a_too_short_old_key(monkeypatch):
    monkeypatch.setenv("OLD_BLIND_INDEX_KEY", "short")
    with pytest.raises(CommandError, match="OLD_BLIND_INDEX_KEY"):
        run("rebuild_phone_hashes")


@pytest.mark.django_db
def test_rebuild_handles_anonymized_accounts():
    with override_settings(BLIND_INDEX_KEY=OLD_BLIND):
        user = User.objects.create_user(PHONES[0])
        anonymize_account(user)
    with override_settings(BLIND_INDEX_KEY=NEW_BLIND):
        run("rebuild_phone_hashes")
        assert raw(user.pk)[1] == crypto.blind_index(f"anonymized:{user.pk}")


@pytest.mark.django_db
def test_rebuild_reports_collisions_without_data_and_continues(users_with_old_blind_key):
    # deux comptes pour le même numéro (hérités d'un changement de clé non outillé)
    other = users_with_old_blind_key[1]
    token = crypto.encrypt("+224622123456")
    with connection.cursor() as cursor:
        cursor.execute("UPDATE accounts_user SET phone = %s WHERE id = %s", [token, other.pk])
    out = StringIO()
    with override_settings(BLIND_INDEX_KEY=NEW_BLIND):
        with pytest.raises(CommandError, match="collision"):
            call_command("rebuild_phone_hashes", stdout=out, stderr=out)
        text = out.getvalue()
        assert "collisions : 1" in text
        assert f"#{other.pk}" in text
        assert "622123456" not in text
        third = users_with_old_blind_key[2]
        assert raw(third.pk)[1] == crypto.blind_index("+224655000001")
        assert raw(other.pk)[1] != crypto.blind_index("+224622123456")


@pytest.mark.django_db
def test_rebuild_works_in_small_batches(users_with_old_blind_key):
    with override_settings(BLIND_INDEX_KEY=NEW_BLIND):
        out = run("rebuild_phone_hashes", "--batch-size", "1")
        assert "recalculées : 3" in out
        assert User.objects.get_by_natural_key(PHONES[2]).pk == users_with_old_blind_key[2].pk


@pytest.mark.django_db
def test_rebuild_reports_unreadable_numbers_and_leaves_them_untouched(users_with_old_blind_key):
    victim = users_with_old_blind_key[0]
    before = raw(victim.pk)[1]
    with connection.cursor() as cursor:
        cursor.execute("UPDATE accounts_user SET phone = 'garbage' WHERE id = %s", [victim.pk])
    out = StringIO()
    with (
        override_settings(BLIND_INDEX_KEY=NEW_BLIND),
        pytest.raises(CommandError, match="illisible"),
    ):
        call_command("rebuild_phone_hashes", stdout=out)
    assert "illisibles : 1" in out.getvalue()
    assert raw(victim.pk)[1] == before


@pytest.mark.django_db
def test_rebuild_dry_run_announces_collisions(users_with_old_blind_key):
    other = users_with_old_blind_key[1]
    with connection.cursor() as cursor:
        cursor.execute(
            "UPDATE accounts_user SET phone = %s WHERE id = %s",
            [crypto.encrypt("+224622123456"), other.pk],
        )
    out = StringIO()
    with override_settings(BLIND_INDEX_KEY=NEW_BLIND):
        # le premier compte garde l'empreinte ancienne : la collision n'apparaît qu'une fois
        # l'un des deux recalculé ; on recalcule d'abord le premier pour la simuler.
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE accounts_user SET phone_hash = %s WHERE id = %s",
                [crypto.blind_index("+224622123456"), users_with_old_blind_key[0].pk],
            )
        with pytest.raises(CommandError, match="collision"):
            call_command("rebuild_phone_hashes", "--dry-run", stdout=out)
    assert "collisions : 1" in out.getvalue()
    assert raw(other.pk)[1] != crypto.blind_index("+224622123456")
