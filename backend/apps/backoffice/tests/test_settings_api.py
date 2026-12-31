"""Paramétrage des tarifs et durées par l'administrateur (BE-065, F-103)."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.tests.factories import ProUserFactory, UserFactory
from apps.backoffice.models import SettingChange
from apps.core import parameters
from apps.payments.models import Tariff
from apps.referentials.tests.factories import CommuneFactory
from apps.trust.tests.helpers import client_for

pytestmark = pytest.mark.django_db

BASE = "/api/v1/backoffice/settings/"
TARIFFS, DURATIONS, CHANGES = f"{BASE}tariffs/", f"{BASE}durations/", f"{BASE}changes/"
REASON = "Grille validée."


def staff(role=User.Role.ADMIN):
    return UserFactory(role=role, is_staff=True)


@pytest.fixture
def admin():
    return staff()


def create(user, amount=5_000, **fields):
    body = {"duration_days": 7, "amount": amount, "reason": REASON, **fields}
    return client_for(user).post(TARIFFS, body, format="json")


def withdraw(user, tariff_id, reason=REASON):
    url = f"{TARIFFS}{tariff_id}/withdraw/"
    return client_for(user).post(url, {"reason": reason}, format="json")


def put(user, key, days, reason=REASON):
    body = {"value_days": days, "reason": reason}
    return client_for(user).put(f"{DURATIONS}{key}/", body, format="json")


def trace() -> list[tuple]:
    return list(
        SettingChange.objects.order_by("pk").values_list("kind", "key", "old_value", "new_value")
    )


def test_an_administrator_creates_a_tariff_and_it_is_traced(admin):
    zone = CommuneFactory()
    create(admin, 5_000, commune=zone.code)

    response = create(admin, 6_000, commune=zone.code)

    assert response.status_code == 201, response.json()
    body = response.json()
    assert body["commune"] == {"code": zone.code, "name": zone.name}
    assert (body["amount"], body["currency"], body["state"]) == (6_000, "GNF", "in_force")
    assert body["withdrawn_at"] is None
    assert trace()[-1] == ("tariff_created", "", 5_000, 6_000)
    change = SettingChange.objects.last()
    assert (change.author_id, change.reason, change.tariff_id) == (admin.pk, REASON, body["id"])


def test_a_replayed_creation_is_neither_written_nor_traced_again(admin):
    first = create(admin).json()

    response = create(admin)

    assert (response.status_code, response.json()["id"]) == (200, first["id"])
    assert len(trace()) == 1


def test_a_future_tariff_is_listed_as_upcoming(admin):
    start = timezone.now() + timedelta(days=3)
    create(admin, 1_000)
    create(admin, 2_000, effective_from=start.isoformat())

    rows = client_for(admin).get(TARIFFS).json()["results"]

    assert [(row["amount"], row["state"]) for row in rows] == [
        (2_000, "upcoming"),
        (1_000, "in_force"),
    ]
    only = client_for(admin).get(TARIFFS, {"state": "upcoming"}).json()["results"]
    assert [row["amount"] for row in only] == [2_000]


def test_withdrawing_a_tariff_keeps_the_line_and_is_traced(admin):
    tariff_id = create(admin).json()["id"]

    response = withdraw(admin, tariff_id)
    replay = withdraw(admin, tariff_id)

    assert response.status_code == replay.status_code == 200, response.json()
    assert response.json()["state"] == "withdrawn"
    assert response.json()["withdrawn_at"] is not None
    assert Tariff.objects.count() == 1
    assert trace()[1:] == [("tariff_withdrawn", "", 5_000, None)]


@pytest.mark.parametrize(
    "fields",
    [
        {"amount": 0},
        {"amount": 1.5},
        {"amount": "5000"},
        {"duration_days": 0},
        {"duration_days": 366},
        {"commune": "nulle-part"},
        {"effective_from": "2020-01-01T00:00:00Z"},
        {"reason": ""},
        {"product": "subscription"},
        {"currency": "EUR"},
    ],
)
def test_an_invalid_tariff_is_refused(admin, fields):
    body = {"duration_days": 7, "amount": 5_000, "reason": REASON, **fields}

    response = client_for(admin).post(TARIFFS, body, format="json")

    assert (response.status_code, response.json()["code"]) == (400, "validation_error")
    assert not Tariff.objects.exists()
    assert not SettingChange.objects.exists()


def test_the_durations_are_listed_with_their_bounds(admin):
    rows = client_for(admin).get(DURATIONS).json()["results"]

    assert [row["key"] for row in rows] == list(parameters.DEFINITIONS)
    assert rows[0] == {
        "key": "listing_expiry",
        "label": "Expiration d'une annonce sans mise à jour",
        "value_days": 60,
        "default_days": 60,
        "min_days": 7,
        "max_days": 730,
    }


def test_an_administrator_changes_a_duration_and_it_is_traced(admin):
    response = put(admin, "review_window", 45)
    replay = put(admin, "review_window", 45)

    assert response.status_code == replay.status_code == 200, response.json()
    assert (response.json()["value_days"], response.json()["default_days"]) == (45, 30)
    assert parameters.current_days("review_window") == 45
    assert trace() == [("duration_changed", "review_window", 30, 45)]


@pytest.mark.parametrize(
    ("key", "days", "status", "code"),
    [
        ("review_window", 0, 400, "validation_error"),
        ("review_window", 366, 400, "validation_error"),
        ("listing_expiry", 6, 400, "validation_error"),
        ("review_window", "45", 400, "validation_error"),
        ("otp_ttl", 45, 404, "not_found"),
    ],
)
def test_an_invalid_duration_is_refused(admin, key, days, status, code):
    response = put(admin, key, days)

    assert (response.status_code, response.json()["code"]) == (status, code)
    assert not SettingChange.objects.exists()


def test_the_changes_are_listed_latest_first(admin):
    create(admin)
    put(admin, "review_window", 45)

    rows = client_for(admin).get(CHANGES).json()["results"]

    assert [row["kind"] for row in rows] == ["duration_changed", "tariff_created"]
    assert set(rows[0]) == {
        "id",
        "kind",
        "key",
        "tariff_id",
        "old_value",
        "new_value",
        "reason",
        "author_id",
        "created_at",
    }
    only = client_for(admin).get(CHANGES, {"kind": "tariff_created"}).json()["results"]
    assert len(only) == 1


def test_a_trace_can_be_neither_changed_nor_deleted(admin):
    put(admin, "review_window", 45)
    change = SettingChange.objects.get()

    with pytest.raises(TypeError):
        change.save()
    with pytest.raises(TypeError):
        change.delete()


def admin_without_staff():
    """Impossible à saisir (contrôle du modèle) : posé en mémoire."""
    user = staff()
    user.is_staff = False
    return user


@pytest.mark.parametrize(
    "intruder",
    [
        lambda: staff(User.Role.MODERATOR),
        lambda: ProUserFactory(verified=True),
        lambda: UserFactory(role=User.Role.ADMIN, is_staff=True, is_active=False),
        admin_without_staff,
    ],
    ids=["moderator", "professional", "disabled-admin", "admin-without-staff"],
)
def test_only_an_administrator_reads_or_writes(admin, intruder):
    tariff_id = create(admin).json()["id"]
    user = intruder()
    client = client_for(user)

    responses = [
        client.get(TARIFFS),
        client.get(DURATIONS),
        client.get(CHANGES),
        create(user, 1),
        withdraw(user, tariff_id),
        put(user, "review_window", 45),
    ]

    assert {response.status_code for response in responses} == {403}
    assert len(trace()) == 1


def test_an_anonymous_visitor_is_refused():
    assert client_for().get(TARIFFS).status_code == 401


def test_the_lists_do_not_grow_in_queries(admin, django_assert_max_num_queries):
    for days in (1, 2, 3, 4):
        create(admin, duration_days=days, commune=CommuneFactory().code)
    client = client_for(admin)

    with django_assert_max_num_queries(2):
        client.get(TARIFFS)
    with django_assert_max_num_queries(2):
        client.get(CHANGES)
