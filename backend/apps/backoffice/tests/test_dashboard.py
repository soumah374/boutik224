"""BE-066 : tableau de bord administrateur (F-104)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import cast

import pytest
from freezegun import freeze_time

from apps.accounts import services as account_services
from apps.accounts.models import User
from apps.accounts.tests.factories import (
    AmbassadorFactory,
    ModeratorFactory,
    ProUserFactory,
    UserFactory,
)
from apps.ambassadors.models import AmbassadorProfile, Registration
from apps.core.models import OutboxEvent, SmsLog
from apps.listings import listing_services
from apps.listings.tests.factories import ListingFactory
from apps.payments.models import PaymentOrder
from apps.payments.tests.factories import PaymentOrderFactory
from apps.shops import services as shop_services
from apps.shops.tests.factories import ActiveShopFactory
from apps.trust.models import Review, Transaction
from apps.trust.tests.helpers import client_for

pytestmark = pytest.mark.django_db

URL = "/api/v1/backoffice/dashboard/"
NOW = datetime(2026, 6, 15, 10, tzinfo=UTC)
# Comptes et vitrines du décor : antérieurs à toutes les périodes lues.
OLD = datetime(2025, 1, 1, tzinfo=UTC)
# Avec days=7 : du 9 au 15 juin ; précédente du 2 au 8 ; celle d'avant du 26 mai au 1er juin.
FIRST = datetime(2026, 6, 9, tzinfo=UTC)
PREVIOUS_FIRST = datetime(2026, 6, 2, tzinfo=UTC)
BEFORE_FIRST = datetime(2026, 5, 26, tzinfo=UTC)
SECOND = timedelta(seconds=1)
EARLIER = PREVIOUS_FIRST + timedelta(days=1)  # dans la période précédente


@pytest.fixture(autouse=True)
def _frozen():
    with freeze_time(NOW):
        yield


@pytest.fixture(autouse=True)
def _prices(settings):
    settings.SMS_UNIT_PRICES_GNF = {"aggregator": Decimal("200"), "operator": Decimal("150.5")}


def make_admin(at=OLD) -> User:
    with freeze_time(at):
        return cast(User, UserFactory(role=User.Role.ADMIN, is_staff=True))


def read(**query) -> dict:
    response = client_for(make_admin()).get(URL, query)
    assert response.status_code == 200, response.content
    return response.json()


def week() -> dict:
    return read(days=7)


def make_shop(**fields):
    with freeze_time(OLD):
        return ActiveShopFactory(**fields)


def publish(shop, at=NOW):
    with freeze_time(at):
        listing = ListingFactory(shop=shop)
        return listing_services.publish_listing(shop.owner, listing.pk)


def visit(shop, at=NOW, status="confirmed") -> Transaction:
    with freeze_time(OLD):
        client = cast(User, UserFactory(verified=True))
    return Transaction.objects.create(
        shop=shop,
        client=client,
        method="qr",
        status=status,
        day=at.date(),
        confirmed_at=None if status in ("pending", "expired") else at,
    )


def review(shop, rating: int, at=NOW, status="published") -> None:
    subject = visit(shop, OLD)
    Review.objects.create(
        transaction=subject, shop=shop, rating=rating, status=status, created_at=at
    )


def payment(amount: int, paid_at=NOW, *, refunded_at=None, due=False) -> PaymentOrder:
    with freeze_time(OLD):
        buyer = ProUserFactory()
    with freeze_time(paid_at):
        order = cast(PaymentOrder, PaymentOrderFactory(buyer=buyer, amount=amount))
        order.transition_to(PaymentOrder.Status.PENDING)
        order.transition_to(PaymentOrder.Status.PAID)
    if refunded_at is not None:
        with freeze_time(refunded_at):
            order.transition_to(PaymentOrder.Status.REFUNDED)
    if due or refunded_at is not None:
        order.refund_due_at = paid_at
        order.save(update_fields=["refund_due_at"])
    return order


def sms(provider: str, at=NOW, status="sent", count=1) -> None:
    with freeze_time(at):
        for _ in range(count):
            SmsLog.objects.create(
                purpose="otp", provider=provider, status=status, recipient_hash="h"
            )


def signup(at=NOW, factory=UserFactory, **fields) -> User:
    with freeze_time(at):
        return factory(**fields)


def forced(user: User, **fields) -> User:
    """Comptes que la validation refuse de créer, mais qu'une base peut porter."""
    User.objects.filter(pk=user.pk).update(**fields)
    user.refresh_from_db()
    return user


def column(body: dict, key: str) -> tuple:
    return body["period"][key], body["previous"][key]


# ----------------------------------------------------------------------------- jeu connu
def test_the_dashboard_of_a_known_data_set():
    loyal, lost, newcomer = make_shop(), make_shop(), make_shop()
    make_shop()  # active mais sans activité
    publish(loyal)
    publish(loyal, EARLIER)
    visit(lost, EARLIER)
    visit(newcomer)
    visit(loyal, BEFORE_FIRST)

    signup()
    signup(factory=ProUserFactory)
    signup(factory=AmbassadorFactory)
    signup(EARLIER)
    signup(factory=ModeratorFactory, is_staff=True)

    review(loyal, 5)
    review(loyal, 4)
    review(newcomer, 4)
    review(lost, 2, EARLIER)

    payment(10_000)
    payment(5_000, EARLIER, refunded_at=NOW)
    payment(7_000, due=True)
    payment(3_000, EARLIER)

    sms("aggregator", count=2)
    sms("operator")
    sms("", status="failed")
    sms("operator", EARLIER, count=3)

    assert week() == {
        "period": {
            "from": "2026-06-09",
            "to": "2026-06-15",
            "signups": {"total": 3, "client": 1, "pro": 1, "ambassador": 1},
            "active_pros": 2,
            "retention": 0.5,
            "reviews": 3,
            "review_average": 4.33,
            "revenue": {"collected": 17_000, "refunded": 5_000, "net": 12_000},
            "sms": {"sent": 3, "cost": 551, "providers_without_price": []},
        },
        "previous": {
            "from": "2026-06-02",
            "to": "2026-06-08",
            "signups": {"total": 1, "client": 1, "pro": 0, "ambassador": 0},
            "active_pros": 2,
            "retention": 1.0,
            "reviews": 1,
            "review_average": 2.0,
            "revenue": {"collected": 8_000, "refunded": 0, "net": 8_000},
            "sms": {"sent": 3, "cost": 452, "providers_without_price": []},
        },
        "active_shops": 4,
        "refunds_due": 7_000,
    }


def test_an_empty_platform():
    body = week()

    assert body["period"] == {
        "from": "2026-06-09",
        "to": "2026-06-15",
        "signups": {"total": 0, "client": 0, "pro": 0, "ambassador": 0},
        "active_pros": 0,
        "retention": None,
        "reviews": 0,
        "review_average": None,
        "revenue": {"collected": 0, "refunded": 0, "net": 0},
        "sms": {"sent": 0, "cost": 0, "providers_without_price": []},
    }
    assert (body["active_shops"], body["refunds_due"]) == (0, 0)


# ----------------------------------------------------------------------- bornes et `days`
@pytest.mark.parametrize(
    ("at", "expected"),
    [
        (FIRST, (1, 0)),
        (FIRST - SECOND, (0, 1)),
        (PREVIOUS_FIRST, (0, 1)),
        (PREVIOUS_FIRST - SECOND, (0, 0)),
    ],
)
def test_periods_break_at_midnight_utc(at, expected):
    publish(make_shop(), at)
    visit(make_shop(), at)
    review(make_shop(), 5, at)
    signup(at)
    payment(1_000, at, refunded_at=at)
    sms("aggregator", at)

    body = week()

    assert column(body, "active_pros") == (expected[0] * 2, expected[1] * 2)
    assert column(body, "reviews") == expected
    assert (body["period"]["signups"]["total"], body["previous"]["signups"]["total"]) == expected
    for key in ("collected", "refunded"):
        assert (body["period"]["revenue"][key], body["previous"]["revenue"][key]) == (
            expected[0] * 1_000,
            expected[1] * 1_000,
        )
    assert (body["period"]["sms"]["sent"], body["previous"]["sms"]["sent"]) == expected


@pytest.mark.parametrize(
    ("query", "first_day"),
    [
        ({}, "2026-05-17"),
        ({"days": ""}, "2026-05-17"),
        ({"days": "1"}, "2026-06-15"),
        ({"days": "90"}, "2026-03-18"),
    ],
)
def test_the_length_of_the_period(query, first_day):
    assert read(**query)["period"]["from"] == first_day


@pytest.mark.parametrize("days", ["0", "91", "-1", "abc", "1.5"])
def test_a_wrong_length_is_refused(days):
    response = client_for(make_admin()).get(URL, {"days": days})

    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"


# ------------------------------------------------------------------------------ pros actifs
def test_a_shop_counts_once_whatever_its_activity():
    shop = make_shop()
    publish(shop)
    publish(shop)
    visit(shop)
    visit(shop)

    assert week()["period"]["active_pros"] == 1


def test_publishing_again_keeps_the_earlier_activity():
    shop = make_shop()
    listing = publish(shop, EARLIER)
    listing_services.mark_sold(shop.owner, listing.pk)
    listing_services.publish_listing(shop.owner, listing.pk)

    body = week()

    assert column(body, "active_pros") == (1, 1)
    assert body["period"]["retention"] == 1.0


@pytest.mark.parametrize("withdrawal", ["delete", "suspend"])
def test_a_listing_withdrawn_since_was_still_published(withdrawal):
    shop = make_shop()
    listing = publish(shop, EARLIER)
    if withdrawal == "delete":
        listing_services.delete_listing(shop.owner, listing.pk)
    else:
        listing_services.suspend_listing(listing.pk)

    assert week()["previous"]["active_pros"] == 1


@pytest.mark.parametrize("status", ["pending", "expired", "cancelled"])
def test_only_a_confirmed_visit_is_activity(status):
    visit(make_shop(), status=status)

    assert week()["period"]["active_pros"] == 0


def test_a_draft_and_another_event_are_not_activity():
    shop = make_shop()
    ListingFactory(shop=shop)
    OutboxEvent.objects.create(event_type="listing.expired", payload={"shop_id": shop.pk})

    assert week()["period"]["active_pros"] == 0


def test_the_events_already_sent_still_count():
    publish(make_shop())
    OutboxEvent.objects.update(published_at=NOW)

    assert week()["period"]["active_pros"] == 1


# ------------------------------------------------------------- état des vitrines, rétention
def _close(shop):
    account_services.anonymize_account(shop.owner)


def _suspend(shop):
    shop_services.suspend_shop(shop.pk)


def _disable(shop):
    User.objects.filter(pk=shop.owner_id).update(is_active=False)


@pytest.mark.parametrize("leave", [_close, _suspend, _disable])
def test_a_shop_gone_since_keeps_its_activity_and_is_lost_for_retention(leave):
    """Même règle pour les deux périodes : sa disparition ne se lit que dans la rétention."""
    kept, gone = make_shop(), make_shop()
    for shop in (kept, gone):
        publish(shop, EARLIER)
        publish(shop)
    leave(gone)

    body = week()

    assert column(body, "active_pros") == (2, 2)
    assert body["period"]["retention"] == 0.5
    assert body["active_shops"] == 1


def test_a_reinstated_shop_counts_again():
    shop = make_shop()
    publish(shop, EARLIER)
    publish(shop)
    shop_services.suspend_shop(shop.pk)
    shop_services.reinstate_shop(shop.pk)

    assert week()["period"]["retention"] == 1.0


def test_retention_is_unknown_without_earlier_activity():
    publish(make_shop())

    body = week()

    assert body["period"]["retention"] is None
    assert body["previous"]["retention"] is None


def test_the_previous_retention_looks_at_the_period_before_it():
    kept, gone = make_shop(), make_shop()
    visit(kept, BEFORE_FIRST)
    visit(gone, PREVIOUS_FIRST - SECOND)
    visit(kept, EARLIER)
    visit(make_shop(), BEFORE_FIRST - SECOND)  # deux périodes plus tôt : hors du calcul

    assert week()["previous"]["retention"] == 0.5


def test_a_closure_today_does_not_rewrite_the_previous_retention():
    shop = make_shop()
    visit(shop, BEFORE_FIRST)
    visit(shop, EARLIER)
    _suspend(shop)

    assert column(week(), "retention") == (0.0, 1.0)


def test_newcomers_never_push_retention_above_one():
    kept = make_shop()
    publish(kept, EARLIER)
    publish(kept)
    for _ in range(3):
        publish(make_shop())

    assert week()["period"]["retention"] == 1.0


def test_retention_is_rounded_to_four_decimals():
    shops = [make_shop() for _ in range(3)]
    for shop in shops:
        visit(shop, EARLIER)
    visit(shops[0])

    assert week()["period"]["retention"] == 0.3333


# --------------------------------------------------------- comptes et équipe interne
@pytest.mark.parametrize("flag", ["is_staff", "is_superuser"])
def test_a_shop_of_the_internal_team_is_ignored(flag):
    shop = make_shop()
    User.objects.filter(pk=shop.owner_id).update(**{flag: True})
    visit(shop)
    visit(shop, EARLIER)

    body = week()

    assert column(body, "active_pros") == (0, 0)
    assert body["active_shops"] == 0


@pytest.mark.parametrize(
    "fields",
    [
        {"role": User.Role.MODERATOR, "is_staff": True},
        {"role": User.Role.ADMIN, "is_staff": True},
        {"role": User.Role.CLIENT, "is_staff": True},
        {"role": User.Role.PRO, "is_superuser": True},
    ],
)
def test_internal_accounts_are_not_signups(fields):
    forced(signup(), **fields)

    assert week()["period"]["signups"]["total"] == 0


def test_an_account_deleted_since_stays_a_signup_of_its_role():
    account_services.anonymize_account(signup(factory=ProUserFactory))

    assert week()["period"]["signups"] == {"total": 1, "client": 0, "pro": 1, "ambassador": 0}


def test_an_assisted_registration_is_one_signup():
    ambassador = signup(OLD, AmbassadorFactory)
    owner = signup(factory=ProUserFactory, verified=True)
    with freeze_time(NOW):
        shop = ActiveShopFactory(owner=owner)
    profile = AmbassadorProfile.objects.create(user=ambassador, code="ABCDEF")
    Registration.objects.create(ambassador=profile, shop=shop)

    assert week()["period"]["signups"] == {"total": 1, "client": 0, "pro": 1, "ambassador": 0}


# ----------------------------------------------------------------------------------- avis
def test_only_displayed_reviews_count():
    shop = make_shop()
    review(shop, 4)
    review(shop, 1, status="hidden")
    review(shop, 1, status="withdrawn")
    review(shop, 2, status="reported")

    body = week()["period"]

    assert (body["reviews"], body["review_average"]) == (2, 3.0)


# -------------------------------------------------------------------------------- revenus
def test_a_refund_is_dated_of_the_refund_and_the_net_may_be_negative():
    payment(9_000, PREVIOUS_FIRST - SECOND, refunded_at=NOW)

    body = week()

    assert body["period"]["revenue"] == {"collected": 0, "refunded": 9_000, "net": -9_000}
    assert body["previous"]["revenue"] == {"collected": 0, "refunded": 0, "net": 0}


def test_unpaid_orders_bring_nothing():
    created = PaymentOrderFactory(amount=1_000)
    failed = PaymentOrderFactory(amount=1_000)
    failed.transition_to(PaymentOrder.Status.FAILED)

    body = week()

    assert created.paid_at is None
    assert body["period"]["revenue"]["collected"] == 0
    assert body["refunds_due"] == 0


def test_the_sums_still_to_refund_do_not_depend_on_the_period():
    payment(2_000, OLD, due=True)
    payment(3_000, due=True)
    payment(4_000, refunded_at=NOW)

    assert week()["refunds_due"] == 5_000
    assert read(days=1)["refunds_due"] == 5_000


# ------------------------------------------------------------------------------------ SMS
@pytest.mark.parametrize("status", ["queued", "sent", "delivered", "failed", "unknown"])
def test_an_sms_accepted_by_a_provider_is_counted_whatever_became_of_it(status):
    sms("aggregator", status=status)

    assert week()["period"]["sms"] == {"sent": 1, "cost": 200, "providers_without_price": []}


def test_an_unknown_price_gives_an_unknown_cost(settings):
    settings.SMS_UNIT_PRICES_GNF = {"aggregator": Decimal("200")}
    sms("aggregator")
    sms("operator")
    sms("old_provider")

    body = week()

    assert body["period"]["sms"] == {
        "sent": 3,
        "cost": None,
        "providers_without_price": ["old_provider", "operator"],
    }
    assert body["previous"]["sms"] == {"sent": 0, "cost": 0, "providers_without_price": []}


@pytest.mark.parametrize("provider", ["dev_file", "memory"])
def test_the_development_providers_cost_nothing(settings, provider):
    settings.SMS_UNIT_PRICES_GNF = {}
    sms(provider)

    assert week()["period"]["sms"] == {"sent": 1, "cost": 0, "providers_without_price": []}


def test_the_total_cost_is_rounded_half_up_once(settings):
    settings.SMS_UNIT_PRICES_GNF = {
        "aggregator": Decimal("0.25"),
        "operator": Decimal("0.25"),
    }
    sms("aggregator")
    sms("operator")

    assert week()["period"]["sms"]["cost"] == 1


# ---------------------------------------------------------------------------------- accès
@pytest.mark.parametrize(
    "fields",
    [
        {"role": User.Role.CLIENT},
        {"role": User.Role.PRO},
        {"role": User.Role.AMBASSADOR},
        {"role": User.Role.MODERATOR, "is_staff": True},
        {"role": User.Role.MODERATOR, "is_staff": True, "is_superuser": True},
        {"role": User.Role.ADMIN, "is_staff": False},
    ],
)
@pytest.mark.parametrize("query", [{}, {"days": "0"}])
def test_administrators_only(fields, query):
    response = client_for(forced(UserFactory(), **fields)).get(URL, query)

    assert response.status_code == 403
    assert response.json()["code"] == "permission_denied"


def test_an_anonymous_visitor_is_refused():
    assert client_for().get(URL).status_code == 401


def test_the_answer_is_not_cached():
    response = client_for(make_admin()).get(URL)

    assert response["Cache-Control"] == "private, no-store"


def test_reading_only():
    assert client_for(make_admin()).post(URL, {}).status_code == 405


# --------------------------------------------------------------------------------- volume
def test_the_number_of_queries_does_not_grow(django_assert_num_queries):
    admin = client_for(make_admin())

    def fill():
        shop = make_shop()
        publish(shop, EARLIER)
        publish(shop)
        visit(shop)
        review(shop, 5)
        payment(1_000)
        sms("aggregator")
        sms("operator", EARLIER)

    fill()
    with django_assert_num_queries(5):
        admin.get(URL)
    for _ in range(4):
        fill()
    with django_assert_num_queries(5):
        assert admin.get(URL).json()["period"]["active_pros"] == 5


def test_the_activity_is_read_once_per_shop(django_assert_num_queries):
    """Sans la tranche de `pro_activity`, PostgreSQL relit chaque source dans chaque compte."""
    admin = client_for(make_admin())

    with django_assert_num_queries(5) as captured:
        admin.get(URL)

    (query,) = [q["sql"] for q in captured if '"active0"' in q["sql"]]
    assert "LIMIT" in query
