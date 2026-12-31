"""Preuve de présence (BE-064-a) : la visite d'un ambassadeur se fait à 500 m au plus de la
boutique. Sinon elle est refusée : ni visite, ni badge, ni commission."""

import logging
import re
from datetime import timedelta

import pytest
from django.db import connection
from django.utils import timezone
from freezegun import freeze_time

from apps.accounts.models import User
from apps.ambassadors import services
from apps.ambassadors.models import Commission, CommissionRate, FieldVisit
from apps.core.exceptions import DomainError
from apps.shops import services as shop_services

from .factories import (
    SHOP_POSITION,
    activate,
    make_admin,
    make_ambassador,
    make_shop,
    refer,
)

pytestmark = pytest.mark.django_db

NORTH, EAST, SOUTH_WEST = 0, 90, 225
FAR = (10.5, -12.0)  # à plus de 200 km


def away(meters: float, bearing: int = NORTH) -> tuple[float, float]:
    """(lat, lng) à `meters` mètres sur le terrain de la boutique (géodésique de PostGIS)."""
    lat, lng = SHOP_POSITION
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT ST_Y(p), ST_X(p) FROM (SELECT ST_Project("
            "ST_GeogFromText(%s), %s, radians(%s))::geometry AS p) AS projected",
            [f"POINT({lng} {lat})", meters, bearing],
        )
        return cursor.fetchone()


@pytest.fixture
def signup():
    """Inscription d'une vitrine active, barème en vigueur : la visite ouvre la commission."""
    CommissionRate.objects.create(amount=1000, effective_from=timezone.now() - timedelta(days=1))
    ambassador, shop = make_ambassador(), make_shop()
    registration, _ = refer(ambassador, shop)
    activate(shop)
    return ambassador.user, shop, registration


def url(registration) -> str:
    return f"/api/v1/ambassadors/me/registrations/{registration.pk}/visits/"


def body(position) -> dict:
    return {"location": {"lat": position[0], "lng": position[1]}}


def move(shop, **change) -> None:
    shop_services.update_shop(shop.owner, shop, **change)


def refusal(actor, shop, position) -> str:
    with pytest.raises(DomainError) as error:
        services.record_field_visit(actor, shop.pk, location=position)
    assert error.value.details == {}
    assert_nothing_happened(shop)
    return error.value.code


def distance_from_the_shop(shop, position) -> float:
    """Mètres mesurés par la base entre la boutique et `position`."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT ST_Distance(location::geography, ST_GeogFromText(%s)) "
            "FROM shops_shop WHERE id = %s",
            [f"SRID=4326;POINT({position[1]} {position[0]})", shop.pk],
        )
        return cursor.fetchone()[0]


def assert_nothing_happened(shop) -> None:
    shop.refresh_from_db()
    assert not FieldVisit.objects.exists()
    assert not Commission.objects.exists()
    assert (shop.field_verified_at, shop.field_verified_location) == (None, None)


# ------------------------------------------------------------------------------- la distance
@pytest.mark.parametrize("bearing", [NORTH, EAST, SOUTH_WEST])
@pytest.mark.parametrize("meters", [0, 200, 499.9])
def test_a_visit_on_the_spot_gives_the_badge_and_the_commission(signup, meters, bearing):
    ambassador, shop, _ = signup

    _, created = services.record_field_visit(ambassador, shop.pk, location=away(meters, bearing))

    shop.refresh_from_db()
    assert created
    assert shop.field_verified_at is not None
    assert Commission.objects.count() == 1


@pytest.mark.parametrize("bearing", [NORTH, EAST, SOUTH_WEST])
@pytest.mark.parametrize("meters", [500.1, 600, 5000])
def test_a_visit_further_than_500_metres_is_refused(signup, meters, bearing):
    ambassador, shop, _ = signup
    assert refusal(ambassador, shop, away(meters, bearing)) == "visit_too_far"


def test_the_limit_itself_is_accepted(signup, monkeypatch):
    """La borne est incluse : la limite est posée à la distance exacte mesurée par la base."""
    ambassador, shop, _ = signup
    position = away(321)
    measured = distance_from_the_shop(shop, position)
    assert shop_services.VISIT_MAX_METERS == 500

    monkeypatch.setattr(shop_services, "VISIT_MAX_METERS", measured)

    assert services.record_field_visit(ambassador, shop.pk, location=position)[1]


# ------------------------------------------------------------------------ position absente
def test_a_visit_without_position_is_refused(signup):
    ambassador, shop, _ = signup
    assert refusal(ambassador, shop, None) == "visit_location_required"


@pytest.mark.parametrize("payload", [{}, {"location": None}])
def test_the_api_requires_the_position(signup, api_client, payload):
    ambassador, shop, registration = signup
    api_client.force_authenticate(ambassador)

    response = api_client.post(url(registration), payload, format="json")

    assert (response.status_code, response.json()["code"]) == (400, "validation_error")
    assert "location" in response.json()["details"]
    assert_nothing_happened(shop)


@pytest.mark.parametrize("position", [SHOP_POSITION, None])
def test_a_shop_without_position_cannot_be_visited(signup, position):
    """La position de l'ambassadeur ne devient jamais la référence."""
    ambassador, shop, _ = signup
    move(shop, location=None)

    assert refusal(ambassador, shop, position) == "shop_location_required"


def test_the_professional_records_the_position_then_the_visit_succeeds(signup, api_client):
    ambassador, shop, registration = signup
    move(shop, location=None)
    api_client.force_authenticate(ambassador)
    response = api_client.post(url(registration), body(SHOP_POSITION), format="json")
    assert response.status_code == 409
    assert response.json()["code"] == "shop_location_required"
    assert "position de sa boutique" in response.json()["message"]

    move(shop, location=SHOP_POSITION)

    assert api_client.post(url(registration), body(SHOP_POSITION), format="json").status_code == 201


# ------------------------------------------------------------------------- rejeu et reprise
def test_a_refused_attempt_does_not_use_up_the_day(signup, api_client):
    ambassador, shop, registration = signup
    api_client.force_authenticate(ambassador)
    assert api_client.post(url(registration), body(FAR), format="json").status_code == 409

    response = api_client.post(url(registration), body(away(100)), format="json")

    assert response.status_code == 201
    assert FieldVisit.objects.count() == Commission.objects.count() == 1


def test_a_replay_from_far_answers_as_before_and_changes_nothing(signup, api_client):
    """Réseau instable : la demande est renvoyée après avoir quitté la boutique."""
    ambassador, shop, registration = signup
    api_client.force_authenticate(ambassador)
    first = api_client.post(url(registration), body(away(100)), format="json")
    stored = FieldVisit.objects.get().location

    again = api_client.post(url(registration), body(FAR), format="json")

    assert (again.status_code, again.json()) == (200, first.json())
    assert FieldVisit.objects.get().location == stored
    assert Commission.objects.count() == 1


def test_a_replay_from_far_never_puts_a_badge_back(signup):
    ambassador, shop, _ = signup
    services.record_field_visit(ambassador, shop.pk, location=SHOP_POSITION)
    move(shop, location=FAR)

    _, created = services.record_field_visit(ambassador, shop.pk, location=SHOP_POSITION)

    shop.refresh_from_db()
    assert not created
    assert shop.field_verified_at is None


def test_yesterdays_visit_does_not_excuse_todays_distance(signup):
    ambassador, shop, _ = signup
    with freeze_time(timezone.now() - timedelta(days=1)):
        services.record_field_visit(ambassador, shop.pk, location=SHOP_POSITION)

    with pytest.raises(DomainError) as error:
        services.record_field_visit(ambassador, shop.pk, location=FAR)

    assert error.value.code == "visit_too_far"
    assert FieldVisit.objects.count() == 1


# ------------------------------------------------------------------------- visite de l'équipe
@pytest.mark.parametrize("position", [None, FAR])
@pytest.mark.parametrize("shop_position", [None, SHOP_POSITION])
def test_the_team_needs_no_position_and_earns_no_commission(signup, position, shop_position):
    _, shop, _ = signup
    move(shop, location=shop_position)

    services.record_field_visit(make_admin(), shop.pk, location=position)

    shop.refresh_from_db()
    assert shop.field_verified_at is not None
    assert not Commission.objects.exists()


# ------------------------------------------------------------------- visites déjà en base
def test_a_visit_recorded_before_the_rule_still_counts_and_is_not_undone():
    """Rien n'est annulé : une visite ancienne sans position compte encore à l'activation."""
    ambassador, shop = make_ambassador(), make_shop()
    refer(ambassador, shop)
    visited_at = timezone.now()
    FieldVisit.objects.create(
        shop=shop, visitor=ambassador.user, visited_at=visited_at, visited_on=visited_at.date()
    )

    replay = services.record_field_visit(ambassador.user, shop.pk, location=FAR)
    activate(shop)
    services.record_activation(shop.pk)

    assert not replay[1]
    assert Commission.objects.count() == FieldVisit.objects.count() == 1


# ------------------------------------------------------------------------------ vie privée
# Horodatages, durées et identifiants système d'une ligne de journal : des nombres quelconques,
# qui peuvent contenir par hasard les chiffres recherchés (une requête de 13,6 ms).
VOLATILE_FIELDS = frozenset(
    {"created", "msecs", "relativeCreated", "duration_ms", "thread", "process"}
)


def journal(records) -> str:
    """Tout ce que les lignes portent (message et champs ajoutés), hors champs de temps et de
    processus et hors adresses mémoire."""
    fields = (
        f"{record.getMessage()} "
        + str({k: v for k, v in vars(record).items() if k not in VOLATILE_FIELDS})
        for record in records
    )
    return re.sub(r"0x[0-9a-f]+", "", " ".join(fields))


@pytest.mark.parametrize("shop_position", [None, SHOP_POSITION])
def test_a_refusal_reveals_neither_the_shop_position_nor_the_distance(
    signup, api_client, caplog, shop_position
):
    ambassador, shop, registration = signup
    attempted = (9.7, -13.6)
    meters = distance_from_the_shop(shop, attempted)  # environ 24,6 km
    move(shop, location=shop_position)
    api_client.force_authenticate(ambassador)

    with caplog.at_level(logging.DEBUG):
        response = api_client.post(url(registration), body(attempted), format="json")

    assert response.status_code == 409
    assert set(response.json()) == {"code", "message", "details"}
    assert response.json()["details"] == {}
    positions = ("9.5092", "13.7122", "9.7", "13.6", "POINT")
    distances = (str(int(meters)), str(round(meters)), str(int(meters / 100) / 10))
    for secret in (*positions, "9.50", "13.71", *distances):
        assert secret not in response.content.decode()
    logged = journal(caplog.records)
    assert "requête traitée" in logged  # les journaux sont bien captés
    for secret in (*positions, *distances):
        assert secret not in logged


# ------------------------------------------------------------------ avant l'activation (QA)
def test_a_far_visit_before_the_activation_is_refused_and_earns_nothing():
    """Le cas principal de fraude : visite de loin, commission attendue à l'activation."""
    CommissionRate.objects.create(amount=1000, effective_from=timezone.now() - timedelta(days=1))
    ambassador, shop = make_ambassador(), make_shop()
    refer(ambassador, shop)

    assert refusal(ambassador.user, shop, away(600)) == "visit_too_far"
    activate(shop)
    services.record_activation(shop.pk)

    assert_nothing_happened(shop)


def test_a_team_visit_the_same_day_does_not_replace_the_ambassadors(signup):
    ambassador, shop, _ = signup
    services.record_field_visit(make_admin(), shop.pk)

    with pytest.raises(DomainError) as error:
        services.record_field_visit(ambassador, shop.pk, location=FAR)

    assert error.value.code == "visit_too_far"
    assert FieldVisit.objects.count() == 1
    assert not Commission.objects.exists()


def test_an_ambassador_whose_role_was_changed_still_proves_the_presence(signup):
    ambassador, shop, _ = signup
    ambassador.role = User.Role.CLIENT
    ambassador.save(update_fields=["role"])

    assert refusal(ambassador, shop, FAR) == "visit_too_far"


# ------------------------------------------------- ambassadeur devenu membre de l'équipe (QA)
def promote(user, role=User.Role.MODERATOR):
    user.role, user.is_staff = role, True
    user.save(update_fields=["role", "is_staff"])
    return user


@pytest.mark.parametrize("role", [User.Role.MODERATOR, User.Role.ADMIN])
def test_an_ambassador_who_joined_the_team_still_proves_the_presence(signup, role):
    """Sur SA propre inscription, la visite ouvrirait sa commission : la preuve reste due."""
    ambassador, shop, _ = signup
    promote(ambassador, role)

    assert refusal(ambassador, shop, None) == "visit_location_required"
    assert refusal(ambassador, shop, FAR) == "visit_too_far"
    assert services.record_field_visit(ambassador, shop.pk, location=SHOP_POSITION)[1]
    assert Commission.objects.count() == 1


def test_a_proven_visit_made_before_joining_the_team_still_counts():
    ambassador, shop = make_ambassador(), make_shop()
    refer(ambassador, shop)
    services.record_field_visit(ambassador.user, shop.pk, location=SHOP_POSITION)
    promote(ambassador.user)

    activate(shop)
    services.record_activation(shop.pk)

    assert Commission.objects.count() == 1
