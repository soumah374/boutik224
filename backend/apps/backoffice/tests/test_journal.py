"""Journal d'audit consultable : toutes les actions d'administration (BE-067)."""

from datetime import timedelta

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from freezegun import freeze_time

from apps.accounts import services as account_services
from apps.accounts import team_services
from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from apps.ambassadors import services as ambassador_services
from apps.ambassadors.models import Commission
from apps.ambassadors.tests.factories import (
    SHOP_POSITION,
    activate,
    make_ambassador,
    make_shop,
    refer,
)
from apps.backoffice import referential_services, services, settings_services
from apps.core import journal
from apps.core.models import AuditEntry, FailedEvent
from apps.listings import listing_services
from apps.payments import boosts
from apps.payments.tests.boost_helpers import confirm, deliver_paid, order_for
from apps.payments.tests.helpers import published_listing
from apps.referentials.tests.factories import CommuneFactory

pytestmark = pytest.mark.django_db

URL = "/api/v1/backoffice/journal/"


def boss():
    return UserFactory(
        role=User.Role.ADMIN, is_staff=True, is_superuser=True, verified=True, full_name="Aïssatou"
    )


def read(client, **params):
    response = client.get(URL, params)
    assert response.status_code == 200, response.content
    return response.json()


def everything(client, **params):
    page = read(client, **params)
    results = page["results"]
    while page["next"]:
        page = client.get(page["next"]).json()
        results += page["results"]
    return results


def ambassador_actions(actor):
    profile = make_ambassador()
    shop = make_shop()
    refer(profile, shop)
    activate(shop)
    ambassador_services.record_field_visit(profile.user, shop.pk, location=SHOP_POSITION)
    commission = Commission.objects.get()
    ambassador_services.create_commission_rate(actor, amount=50_000, effective_from=None)
    ambassador_services.price_commission(actor, commission.pk)
    ambassador_services.mark_commission_paid(actor, commission.pk)
    ambassador_services.set_ambassador_active(actor, profile.pk, False)
    ambassador_services.set_ambassador_active(actor, profile.pk, True)
    ambassador_services.record_field_visit(actor, shop.pk)
    ambassador_services.revoke_field_verification(actor, shop.pk)
    return profile, shop


def refunded_order(actor):
    listing = published_listing()
    order = order_for(listing, CommuneFactory())
    confirm(order)
    listing_services.delete_listing(listing.shop.owner, listing.pk)
    deliver_paid(order)
    boosts.mark_refunded(actor, order.pk)
    return order


def django_admin_writes(actor):
    staff = Client()
    staff.force_login(actor)
    added = staff.post(reverse("admin:auth_group_add"), {"name": "support"})
    assert added.status_code == 302
    failed = FailedEvent.objects.create(
        event_id="0b6f3c1e-8a52-4d0a-9c1b-2f7e5a4d9c11",
        event_type="x.y",
        consumer="c",
        status=FailedEvent.Status.FAILED,
    )
    staff.post(
        reverse("admin:core_failedevent_changelist"),
        {"action": "replay", "_selected_action": [failed.pk]},
    )


def do_everything(actor):
    shop = make_shop()
    services.moderate(actor, "shop", activate(shop).pk, "suspend", note="Abus.", reason="spam")
    settings_services.set_duration(actor, "review_window", 20, reason="Essai.")
    referential_services.create(actor, "trade", code="soudure-x", name="Soudure X", position=1)
    account_services.issue_admin_otp(actor, "+224622111222", "Pas de SMS")
    member = UserFactory(verified=True)
    team_services.suspend_account(actor, member.pk, reason="Fraude.")
    team_services.reactivate_account(actor, member.pk, reason="Erreur.")
    team_services.set_team_role(actor, member.pk, User.Role.MODERATOR, reason="Renfort.")
    team_services.set_team_role(actor, member.pk, User.Role.ADMIN, reason="Promotion.")
    team_services.remove_from_team(actor, member.pk, reason="Départ.")
    ambassador_actions(actor)
    refunded_order(actor)
    django_admin_writes(actor)


EXPECTED = {
    "moderation.suspend",
    "settings.duration_changed",
    "referential.created",
    "otp.generated",
    "account.suspended",
    "account.reactivated",
    "team.appointed",
    "team.role_changed",
    "team.removed",
    "ambassador.granted",
    "ambassador.code_disabled",
    "ambassador.code_enabled",
    "commission_rate.created",
    "commission.priced",
    "commission.paid",
    "field_verification.recorded",
    "field_verification.revoked",
    "boost.refunded",
    "admin.added",
    "admin.changed",
}


def test_every_administration_action_is_listed_with_who_what_when(api_client):
    actor = boss()
    before = timezone.now() - timedelta(seconds=1)
    do_everything(actor)
    api_client.force_authenticate(actor)

    rows = everything(api_client, limit=3)

    assert {row["action"] for row in rows} >= EXPECTED
    assert len({row["id"] for row in rows}) == len(rows)
    dates = [row["created_at"] for row in rows]
    assert dates == sorted(dates, reverse=True)
    for row in rows:
        assert set(row) == {
            "id",
            "source",
            "created_at",
            "actor",
            "action",
            "target_type",
            "target_id",
            "reason",
            "details",
        }
        assert row["created_at"] > before.isoformat()[:19]
    mine = {row["actor"]["id"] for row in rows if row["action"] in EXPECTED}
    assert actor.pk in mine
    named = next(row for row in rows if row["action"] == "team.removed")
    assert named["actor"] == {"id": actor.pk, "name": "Aïssatou"}
    assert named["reason"] == "Départ."


def test_a_cancelled_commission_is_listed(api_client):
    actor = boss()
    profile = make_ambassador()
    shop = make_shop()
    refer(profile, shop)
    activate(shop)
    ambassador_services.record_field_visit(profile.user, shop.pk, location=SHOP_POSITION)
    commission = Commission.objects.get()

    ambassador_services.cancel_commission(actor, commission.pk)

    api_client.force_authenticate(actor)
    (row,) = read(api_client, target_type="commission")["results"]
    assert (row["action"], row["target_id"]) == ("commission.cancelled", str(commission.pk))


def test_a_replayed_request_writes_nothing():
    actor = boss()
    profile = make_ambassador()
    before = AuditEntry.objects.count()

    ambassador_services.set_ambassador_active(actor, profile.pk, True)
    ambassador_services.grant_ambassador(actor, profile.user)

    assert AuditEntry.objects.count() == before


def test_an_action_without_its_trace_does_not_happen(monkeypatch):
    actor = boss()
    profile = make_ambassador()

    def broken(*args, **kwargs):
        raise RuntimeError("journal indisponible")

    monkeypatch.setattr(journal, "record", broken)
    with pytest.raises(RuntimeError):
        ambassador_services.set_ambassador_active(actor, profile.pk, False)
    profile.refresh_from_db()
    assert profile.is_active


def test_no_number_is_ever_shown(api_client):
    actor = boss()
    shop = activate(make_shop())
    services.moderate(
        actor, "shop", shop.pk, "suspend", note="Appeler le 622 33 44 55", reason="spam"
    )
    account_services.issue_admin_otp(actor, "+224622111222", "Rappel au 622 33 44 55")
    django_admin_writes(actor)
    api_client.force_authenticate(actor)

    body = api_client.get(URL, {"limit": 100}).content.decode()

    assert "33 44 55" not in body and "622111222" not in body and "**22" not in body


def test_filters_by_source_actor_and_target(api_client):
    actor, other = boss(), boss()
    member = UserFactory()
    team_services.suspend_account(actor, member.pk, reason="a")
    team_services.reactivate_account(other, member.pk, reason="b")
    shop = activate(make_shop())
    services.moderate(actor, "shop", shop.pk, "suspend", note="x", reason="spam")
    api_client.force_authenticate(actor)

    def actions(**params):
        return [row["action"] for row in read(api_client, **params)["results"]]

    assert actions(source="moderation") == ["moderation.suspend"]
    assert actions(actor_id=other.pk) == ["account.reactivated"]
    assert actions(target_type="account", target_id=member.pk) == [
        "account.reactivated",
        "account.suspended",
    ]
    assert actions(target_type="shop", target_id=shop.pk) == ["moderation.suspend"]
    assert actions(target_type="inconnu") == []


def test_the_number_of_queries_does_not_grow(api_client, django_assert_max_num_queries):
    actor = boss()
    do_everything(actor)
    api_client.force_authenticate(actor)
    with django_assert_max_num_queries(8):
        read(api_client, limit=100)


@pytest.mark.parametrize("cursor", ["abc", "", "MjAyNnx4fDE"])
def test_a_bad_cursor_is_not_found(api_client, cursor):
    api_client.force_authenticate(boss())
    assert api_client.get(URL, {"cursor": cursor}).status_code == 404


@pytest.mark.parametrize("params", [{"source": "x"}, {"actor_id": "abc"}, {"target_id": "1"}])
def test_bad_filters_are_refused(api_client, params):
    api_client.force_authenticate(boss())
    assert api_client.get(URL, params).status_code == 400


def test_the_journal_is_for_administrators(api_client):
    assert api_client.get(URL).status_code == 401
    api_client.force_authenticate(UserFactory(role=User.Role.MODERATOR, is_staff=True))
    assert api_client.get(URL).status_code == 403
    assert api_client.post(URL).status_code in (403, 405)


def test_lines_written_at_the_same_instant_are_neither_lost_nor_repeated(api_client):
    actor = boss()
    with freeze_time("2027-01-04T12:00:00Z"):
        do_everything(actor)
    api_client.force_authenticate(actor)

    one_by_one = everything(api_client, limit=1)
    at_once = read(api_client, limit=100)["results"]

    assert [row["id"] for row in one_by_one] == [row["id"] for row in at_once]
    assert {row["action"] for row in one_by_one} >= EXPECTED


def test_every_kind_of_target_can_be_filtered(api_client):
    actor = boss()
    do_everything(actor)
    settings_services.create_tariff(
        actor, product="listing_boost", duration_days=3, amount=500, reason="Grille."
    )
    api_client.force_authenticate(actor)
    rows = read(api_client, limit=100)["results"]

    targets = {(row["target_type"], row["target_id"]) for row in rows}
    assert {kind for kind, _ in targets} >= {"tariff", "duration", "trade", "auth.group"}
    for kind, target_id in targets:
        for params in ({"target_type": kind}, {"target_type": kind, "target_id": target_id}):
            if params.get("target_id", "") is None:
                continue
            found = read(api_client, limit=100, **params)["results"]
            assert found and {row["target_type"] for row in found} == {kind}, params
    for kind in ("tariff", "account", "shop"):
        assert read(api_client, target_type=kind, target_id="abc")["results"] == []
