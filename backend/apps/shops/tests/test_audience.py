"""BE-031 : vitrine publique sans donnée privée, compteurs asynchrones et dédupliqués."""

import json

import pytest
import redis
from django.conf import settings as django_settings
from freezegun import freeze_time

from apps.accounts.models import User
from apps.accounts.services import anonymize_account
from apps.core.models import OutboxEvent
from apps.core.redis_client import get_redis
from apps.core.tasks import dispatch_event
from apps.listings.tests.helpers import client_for
from apps.shops import audience
from apps.shops.models import Shop, ShopDailyStat

from .factories import ActiveShopFactory

pytestmark = pytest.mark.django_db

EVENT = "shop.interaction"


@pytest.fixture
def shop():
    return ActiveShopFactory(name="Atelier Mariama", phone="+224622999999")


def url(shop, suffix: str) -> str:
    return f"/api/v1/shops/{shop.pk}/{suffix}/"


def send(shop, kind="view", *, user=None, ip="10.1.1.1", agent="Android 12"):
    return client_for(user).post(
        url(shop, "interactions"),
        {"kind": kind},
        format="json",
        REMOTE_ADDR=ip,
        HTTP_USER_AGENT=agent,
    )


def deliver(times: int = 1) -> None:
    for event in OutboxEvent.objects.filter(event_type=EVENT).order_by("id"):
        for _ in range(times):
            dispatch_event.apply(args=[str(event.uid), event.event_type, event.payload])


def counts(shop) -> dict[str, int]:
    return {row.kind: row.count for row in ShopDailyStat.objects.filter(shop=shop)}


# ------------------------------------------------------------------------ lecture publique
def test_the_public_page_exposes_only_public_fields(shop):
    body = client_for(None).get(f"/api/v1/shops/{shop.pk}/").json()

    assert set(body) == {
        "id",
        "name",
        "description",
        "status",
        "trades",
        "quartier",
        "commune",
        "location",
        "opening_hours",
        "phone",
        "whatsapp_url",
        "photos",
        "rating_average",
        "rating_count",
    }
    assert shop.owner.phone not in json.dumps(body)


# ------------------------------------------------------------------------------- compteurs
def test_an_interaction_is_counted_by_the_bus_not_by_the_request(shop):
    response = send(shop)

    assert (response.status_code, response.content) == (202, b"")
    assert counts(shop) == {}
    deliver(times=2)  # livraison au moins une fois
    assert counts(shop) == {"view": 1}


def test_each_kind_has_its_own_counter(shop):
    for kind in ("view", "call", "whatsapp"):
        send(shop, kind)
    send(shop, "call", ip="10.1.1.2")
    deliver()

    assert counts(shop) == {"view": 1, "call": 2, "whatsapp": 1}


def test_a_visitor_counts_once_a_day_for_each_shop(shop):
    other = ActiveShopFactory()
    with freeze_time("2026-01-05 08:00:00") as clock:
        assert [send(shop).status_code for _ in range(3)] == [202] * 3
        send(other)
        clock.move_to("2026-01-05 23:59:00")
        send(shop)
        clock.move_to("2026-01-06 00:01:00")
        send(shop)
        deliver()

    rows = ShopDailyStat.objects.filter(shop=shop).order_by("day")
    assert [(str(row.day), row.count) for row in rows] == [("2026-01-05", 1), ("2026-01-06", 1)]
    assert counts(other) == {"view": 1}


def test_two_phones_behind_the_same_address_are_two_visitors(shop):
    """Les opérateurs mobiles partagent une adresse entre de nombreux clients."""
    send(shop, agent="Android 12")
    send(shop, agent="Android 13")
    deliver()

    assert counts(shop) == {"view": 2}


def test_a_signed_in_visitor_is_recognised_on_any_network(shop):
    user = User.objects.create_user("+224622111111")
    send(shop, user=user, ip="10.1.1.1")
    send(shop, user=user, ip="10.9.9.9", agent="Autre")
    deliver()

    assert counts(shop) == {"view": 1}


def test_the_day_is_the_one_of_the_interaction_not_of_the_delivery(shop):
    with freeze_time("2026-01-05 23:59:00"):
        send(shop)
    with freeze_time("2026-01-06 00:10:00"):
        deliver()

    assert str(ShopDailyStat.objects.get().day) == "2026-01-05"


def test_the_owner_does_not_count(shop):
    assert send(shop, user=shop.owner).status_code == 202
    assert not OutboxEvent.objects.filter(event_type=EVENT).exists()


@pytest.mark.parametrize("hidden", ["suspended", "closed", "disabled", "unknown"])
def test_a_shop_that_is_not_public_answers_404(shop, hidden):
    if hidden == "disabled":
        User.objects.filter(pk=shop.owner_id).update(is_active=False)
    elif hidden == "unknown":
        shop.pk += 1000
    else:
        Shop.objects.filter(pk=shop.pk).update(status=hidden)

    assert send(shop).status_code == 404
    assert send(shop, user=shop.owner).status_code == 404
    assert not OutboxEvent.objects.filter(event_type=EVENT).exists()


@pytest.mark.parametrize("body", [{}, {"kind": "sms"}, {"kind": ""}])
def test_an_unknown_kind_is_refused(shop, body):
    response = client_for(None).post(url(shop, "interactions"), body, format="json")
    assert (response.status_code, response.json()["code"]) == (400, "validation_error")


def test_nothing_identifies_the_visitor(shop):
    user = User.objects.create_user("+224622111111")
    send(shop, ip="10.1.2.3", agent="Agent-Particulier")
    send(shop, user=user)

    payloads = [event.payload for event in OutboxEvent.objects.filter(event_type=EVENT)]
    assert all(set(payload) == {"shop_id", "kind", "day"} for payload in payloads)
    keys = " ".join(str(key) for key in get_redis().keys("*audience*"))
    assert "audience" in keys
    assert "10.1.2.3" not in keys and "Agent-Particulier" not in keys


def test_an_address_cannot_inflate_the_counters_without_limit(shop, settings):
    settings.SHOP_AUDIENCE_IP_LIMIT = 3
    statuses = [send(shop, agent=f"Agent {index}").status_code for index in range(5)]
    assert statuses == [202, 202, 202, 429, 429]
    assert send(shop, ip="10.5.5.5").status_code == 202


def test_without_redis_the_visit_is_not_counted_but_accepted(shop, monkeypatch):
    def down():
        raise redis.ConnectionError("down")

    monkeypatch.setattr(audience, "get_redis", down)
    monkeypatch.setattr(audience, "hit", lambda *args, **kwargs: down())

    assert send(shop).status_code == 202
    assert not OutboxEvent.objects.filter(event_type=EVENT).exists()


def test_the_default_limit():
    assert django_settings.SHOP_AUDIENCE_IP_LIMIT == 300


# ------------------------------------------------------------------- lecture du propriétaire
def _stat(shop, day, kind, count):
    ShopDailyStat.objects.create(shop=shop, day=day, kind=kind, count=count)


def test_the_owner_reads_the_totals_and_the_days(shop):
    _stat(shop, "2026-01-01", "view", 50)  # hors période
    _stat(shop, "2026-01-04", "view", 5)
    _stat(shop, "2026-01-10", "view", 2)
    _stat(shop, "2026-01-10", "call", 1)
    _stat(ActiveShopFactory(), "2026-01-10", "view", 99)

    with freeze_time("2026-01-10 12:00:00"):
        body = client_for(shop.owner).get(url(shop, "stats"), {"days": 7}).json()

    assert body == {
        "from": "2026-01-04",
        "to": "2026-01-10",
        "totals": {"view": 7, "call": 1, "whatsapp": 0},
        "days": [
            {"day": "2026-01-04", "view": 5, "call": 0, "whatsapp": 0},
            {"day": "2026-01-10", "view": 2, "call": 1, "whatsapp": 0},
        ],
    }


def test_the_default_period_is_thirty_days(shop):
    with freeze_time("2026-01-30 12:00:00"):
        body = client_for(shop.owner).get(url(shop, "stats")).json()
    assert (body["from"], body["to"], body["days"]) == ("2026-01-01", "2026-01-30", [])


@pytest.mark.parametrize("days", ["0", "91", "abc"])
def test_the_period_is_bounded(shop, days):
    response = client_for(shop.owner).get(url(shop, "stats"), {"days": days})
    assert (response.status_code, response.json()["code"]) == (400, "validation_error")


def test_the_statistics_are_private(shop):
    stranger = ActiveShopFactory().owner
    assert client_for(None).get(url(shop, "stats")).status_code == 401
    assert client_for(stranger).get(url(shop, "stats")).status_code == 403
    Shop.objects.filter(pk=shop.pk).update(status="suspended")
    assert client_for(stranger).get(url(shop, "stats")).status_code == 404
    assert client_for(shop.owner).get(url(shop, "stats")).status_code == 200


def test_deleting_the_account_deletes_its_statistics(shop):
    send(shop)
    _stat(shop, "2026-01-04", "view", 5)
    anonymize_account(shop.owner)
    assert not ShopDailyStat.objects.exists()

    deliver()  # interaction encore dans le bus au moment de la suppression

    assert not ShopDailyStat.objects.exists()
