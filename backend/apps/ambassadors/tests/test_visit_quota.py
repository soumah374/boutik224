"""Quota des visites refusées pour distance (BE-064-a, revue QA) : sans lui, des essais répétés
finissent par tomber à moins de 500 m de la boutique."""

import logging
from datetime import timedelta

import pytest
import redis
from django.utils import timezone
from freezegun import freeze_time

from apps.ambassadors import services
from apps.ambassadors.models import FieldVisit
from apps.core.exceptions import DomainError
from apps.shops import services as shop_services

from .factories import SHOP_POSITION, make_admin, make_ambassador, make_shop, refer

pytestmark = pytest.mark.django_db

FAR = (10.5, -12.0)
DAY = 24 * 3600


@pytest.fixture
def signup():
    ambassador, shop = make_ambassador(), make_shop()
    registration, _ = refer(ambassador, shop)
    return ambassador.user, shop, registration


def attempt(actor, shop, position=FAR) -> str:
    """Code du refus, ou `created` / `replayed`."""
    try:
        _, created = services.record_field_visit(actor, shop.pk, location=position)
    except DomainError as error:
        return error.code
    return "created" if created else "replayed"


def exhaust(actor, shop) -> None:
    assert [attempt(actor, shop) for _ in range(5)] == ["visit_too_far"] * 5


def post(api_client, registration, position):
    url = f"/api/v1/ambassadors/me/registrations/{registration.pk}/visits/"
    payload = {"location": {"lat": position[0], "lng": position[1]}}
    return api_client.post(url, payload, format="json")


def move(shop, **change) -> None:
    shop_services.update_shop(shop.owner, shop, **change)


def test_after_five_refusals_even_a_near_attempt_waits(signup, api_client):
    ambassador, shop, registration = signup
    api_client.force_authenticate(ambassador)
    assert [post(api_client, registration, FAR).status_code for _ in range(5)] == [409] * 5

    for position in (FAR, SHOP_POSITION):
        response = post(api_client, registration, position)
        assert (response.status_code, response.json()["code"]) == (429, "rate_limited")
        assert DAY - 60 <= int(response["Retry-After"]) <= DAY

    assert not FieldVisit.objects.exists()


def test_four_refusals_leave_room_for_the_visit(signup):
    ambassador, shop, _ = signup
    for _ in range(4):
        attempt(ambassador, shop)

    assert attempt(ambassador, shop, SHOP_POSITION) == "created"


def test_accepted_visits_are_not_counted(signup):
    ambassador, shop, _ = signup
    start = timezone.now()
    for minute in range(6):  # six visites acceptées dans la même fenêtre de 24 h
        FieldVisit.objects.all().delete()
        with freeze_time(start + timedelta(minutes=minute)):
            assert attempt(ambassador, shop, SHOP_POSITION) == "created"
    FieldVisit.objects.all().delete()

    exhaust(ambassador, shop)


@pytest.mark.parametrize(
    ("change", "position", "code"),
    [
        ({}, None, "visit_location_required"),
        ({"location": None}, FAR, "shop_location_required"),
        ({"quartier": None}, FAR, "shop_place_required"),
    ],
)
def test_only_a_refusal_for_distance_is_counted(signup, change, position, code):
    ambassador, shop, _ = signup
    quartier = shop.quartier
    move(shop, **change)
    assert [attempt(ambassador, shop, position) for _ in range(6)] == [code] * 6

    move(shop, location=SHOP_POSITION, quartier=quartier)

    exhaust(ambassador, shop)


def test_the_replay_answers_200_when_the_quota_is_exhausted(signup, api_client):
    ambassador, shop, registration = signup
    api_client.force_authenticate(ambassador)
    for _ in range(4):
        post(api_client, registration, FAR)
    assert post(api_client, registration, SHOP_POSITION).status_code == 201
    FieldVisit.objects.update(visited_on=timezone.now().date() - timedelta(days=1))
    assert post(api_client, registration, FAR).status_code == 409  # cinquième refus
    assert post(api_client, registration, SHOP_POSITION).status_code == 429
    FieldVisit.objects.update(visited_on=timezone.now().date())

    assert post(api_client, registration, FAR).status_code == 200


def test_the_quota_is_per_registration(signup):
    ambassador, shop, _ = signup
    other = make_shop()
    refer(ambassador.ambassador_profile, other)

    exhaust(ambassador, shop)

    assert attempt(ambassador, other) == "visit_too_far"


def test_the_team_is_never_limited(signup):
    ambassador, shop, _ = signup
    exhaust(ambassador, shop)

    assert attempt(make_admin(), shop) == "created"


def test_the_limit_and_the_window_are_settings(signup, settings):
    ambassador, shop, _ = signup
    settings.AMBASSADOR_VISIT_REFUSAL_LIMIT = 1
    settings.AMBASSADOR_VISIT_REFUSAL_WINDOW_SECONDS = 60
    assert attempt(ambassador, shop) == "visit_too_far"

    with pytest.raises(DomainError) as error:
        services.record_field_visit(ambassador, shop.pk, location=SHOP_POSITION)

    assert error.value.code == "rate_limited"
    assert 1 <= error.value.retry_after <= 60


def test_without_redis_the_distance_is_still_checked_without_limit(signup, monkeypatch, caplog):
    """Même règle que le quota du code : ouvert, et signalé dans les journaux."""
    ambassador, shop, _ = signup

    def down(*args, **kwargs):
        raise redis.ConnectionError("down")

    monkeypatch.setattr(services, "hit", down)

    assert [attempt(ambassador, shop) for _ in range(7)] == ["visit_too_far"] * 7
    assert attempt(ambassador, shop, SHOP_POSITION) == "created"
    assert "ambassador_visit_quota_unavailable" in caplog.text


def test_a_failed_refund_does_not_lose_the_visit(signup, monkeypatch):
    ambassador, shop, _ = signup

    def down(*args, **kwargs):
        raise redis.ConnectionError("down")

    monkeypatch.setattr(services, "refund", down)

    assert attempt(ambassador, shop, SHOP_POSITION) == "created"


def test_refusals_and_the_quota_are_logged_with_identifiers_only(signup, caplog):
    ambassador, shop, registration = signup
    with caplog.at_level(logging.INFO, logger="apps.ambassadors"):
        for _ in range(6):
            attempt(ambassador, shop, (9.7, -13.6))

    lines = [r.getMessage() for r in caplog.records if r.name == "apps.ambassadors.services"]
    who = f"registration={registration.pk} ambassador={registration.ambassador_id}"
    assert lines.count(f"ambassador_visit_refused reason=too_far {who}") == 5
    assert lines.count(f"ambassador_visit_quota_reached {who}") == 1
    assert lines.count(f"ambassador_visit_refused reason=rate_limited {who}") == 1
    assert len(lines) == 7
    for secret in ("9.7", "13.6", "9.5092", "13.7122"):
        assert secret not in " ".join(lines)


def test_retry_after_is_what_remains_of_the_window(signup, api_client):
    ambassador, shop, registration = signup
    api_client.force_authenticate(ambassador)
    start = timezone.now()
    with freeze_time(start):
        exhaust(ambassador, shop)

    with freeze_time(start + timedelta(hours=10)):
        response = post(api_client, registration, SHOP_POSITION)

    remaining = DAY - 10 * 3600
    assert response.status_code == 429
    assert remaining - 60 <= int(response["Retry-After"]) <= remaining


@pytest.mark.parametrize(
    ("change", "position", "reason"),
    [({}, None, "no_position"), ({"location": None}, FAR, "no_location")],
)
def test_a_refusal_without_position_is_logged_too(signup, caplog, change, position, reason):
    ambassador, shop, registration = signup
    move(shop, **change)

    with caplog.at_level(logging.WARNING, logger="apps.ambassadors"):
        attempt(ambassador, shop, position)

    who = f"registration={registration.pk} ambassador={registration.ambassador_id}"
    assert f"ambassador_visit_refused reason={reason} {who}" in [
        record.getMessage() for record in caplog.records
    ]
