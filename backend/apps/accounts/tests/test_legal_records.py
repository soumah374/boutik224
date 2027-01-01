"""BE-075 : preuve en ajout seul, concurrence, suppression du compte, admin en lecture seule."""

import threading
from typing import cast

import pytest
from django.db import connection
from django.db.models import ProtectedError

from apps.accounts import legal_services, services
from apps.accounts.errors import AccountDisabledError
from apps.accounts.models import LegalAcceptance, User

from .factories import UserFactory
from .legal_helpers import PRIVACY, TERMS, publish

pytestmark = pytest.mark.django_db

ADMIN_URL = "/admin/accounts/legalacceptance/"
PHONE = "+224621234567"


@pytest.fixture(autouse=True)
def _published(settings):
    publish(settings)


def member(**kwargs) -> User:
    return cast(User, UserFactory(verified=True, **kwargs))


def accept(user) -> None:
    legal_services.accept_documents(user, terms_version=TERMS, privacy_version=PRIVACY)


def test_only_what_proves_the_agreement_is_stored():
    names = {field.name for field in LegalAcceptance._meta.concrete_fields}

    assert names == {"id", "user", "document", "version", "context", "accepted_at"}


def test_a_record_cannot_be_changed_or_erased():
    accept(member())
    record = LegalAcceptance.objects.first()
    assert record is not None

    with pytest.raises(TypeError):
        record.save()
    with pytest.raises(TypeError):
        record.delete()
    with pytest.raises(TypeError):
        LegalAcceptance.objects.update(version="2000-01-01")
    with pytest.raises(TypeError):
        LegalAcceptance.objects.all().delete()
    assert LegalAcceptance.objects.count() == 2


def test_an_account_with_agreements_cannot_be_hard_deleted():
    user = member()
    accept(user)

    with pytest.raises(ProtectedError):
        user.delete()


def test_deleting_the_account_keeps_the_proof_without_personal_data():
    user = member(phone=PHONE, full_name="Mariama Diallo")
    accept(user)
    before = list(LegalAcceptance.objects.order_by("pk").values())

    services.anonymize_account(user)

    assert list(LegalAcceptance.objects.order_by("pk").values()) == before
    account = User.objects.get(pk=user.pk)
    assert (account.phone, account.full_name) == (None, "")


@pytest.mark.parametrize("state", [{"is_active": False}, {"anonymized_at": "2027-01-01T00:00Z"}])
def test_an_account_closed_meanwhile_records_nothing(state):
    """La session était valable à l'arrivée de la demande ; le compte est relu sous verrou."""
    user = member()
    User.objects.filter(pk=user.pk).update(**state)

    with pytest.raises(AccountDisabledError):
        accept(user)
    assert not LegalAcceptance.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_two_simultaneous_requests_record_each_document_once():
    user = member()
    start = threading.Barrier(2)
    errors: list[BaseException] = []

    def run() -> None:
        try:
            start.wait(timeout=5)
            accept(user)
        except BaseException as error:  # noqa: BLE001
            errors.append(error)
        finally:
            connection.close()

    threads = [threading.Thread(target=run) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)

    assert errors == []
    assert LegalAcceptance.objects.count() == 2


# ------------------------------------------------------------------ admin
def superuser() -> User:
    return User.objects.create_superuser("+224622999999", "mot-de-passe-solide-224")


def test_the_admin_shows_agreements_without_any_phone_number(client):
    user = member(phone=PHONE)
    accept(user)
    client.force_login(superuser())
    record = LegalAcceptance.objects.first()
    assert record is not None

    for url in (ADMIN_URL, f"{ADMIN_URL}{record.pk}/change/", f"{ADMIN_URL}?q={user.pk}"):
        response = client.get(url)
        page = response.content.decode()

        assert response.status_code == 200
        assert f"#{user.pk}" in page
        assert PHONE not in page
        assert "******67" not in page


def test_the_admin_is_read_only(client):
    accept(member())
    client.force_login(superuser())
    record = LegalAcceptance.objects.first()
    assert record is not None

    assert client.get(f"{ADMIN_URL}add/").status_code == 403
    assert client.post(f"{ADMIN_URL}{record.pk}/change/", {"version": "x"}).status_code == 403
    assert client.post(f"{ADMIN_URL}{record.pk}/delete/", {"post": "yes"}).status_code == 403
    assert LegalAcceptance.objects.count() == 2
