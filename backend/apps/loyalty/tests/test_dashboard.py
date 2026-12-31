"""BE-060 : tableau de bord du professionnel (F-80)."""

from datetime import UTC, datetime, timedelta

import pytest
from freezegun import freeze_time

from apps.accounts import services as account_services
from apps.accounts.models import User
from apps.accounts.tests.factories import ModeratorFactory, UserFactory
from apps.core.crypto import blind_index
from apps.loyalty import events
from apps.shops.models import Shop, ShopDailyStat
from apps.trust import report_services, review_services
from apps.trust import services as trust_services
from apps.trust.models import Review, Transaction

from .helpers import client_for, make_client, make_program, make_shop

pytestmark = pytest.mark.django_db

NOW = datetime(2026, 6, 15, 10, tzinfo=UTC)
TODAY = NOW.date()
# Avec days=7 : période du 9 au 15 juin, précédente du 2 au 8 juin.
FIRST = datetime(2026, 6, 9, tzinfo=UTC)
PREVIOUS_FIRST = datetime(2026, 6, 2, tzinfo=UTC)
SECOND = timedelta(seconds=1)
HASH = blind_index("+224664900222")


@pytest.fixture(autouse=True)
def _frozen():
    with freeze_time(NOW):
        yield


@pytest.fixture
def shop():
    shop = make_shop()
    make_program(shop, goal=10)
    return shop


def url(shop) -> str:
    return f"/api/v1/shops/{shop.pk}/dashboard/"


def read(shop, **query) -> dict:
    response = client_for(shop.owner).get(url(shop), query)
    assert response.status_code == 200, response.content
    return response.json()


def week(shop) -> dict:
    return read(shop, days=7)


def payload(subject) -> dict:
    return {
        "version": 1,
        "transaction_id": subject.pk,
        "shop_id": subject.shop_id,
        "client_id": subject.client_id,
    }


def visit(shop, at=NOW, client=None, *, phone_hash="", credit=True) -> Transaction:
    """Passage confirmé à l'instant `at`, crédité comme par le worker."""
    if client is None and not phone_hash:
        client = make_client()
    subject = Transaction.objects.create(
        shop=shop,
        client=client,
        client_phone_hash=phone_hash,
        method="qr",
        status="confirmed",
        day=at.date(),
        confirmed_at=at,
    )
    if credit:
        events.on_transaction_confirmed("evt", payload(subject))
    return subject


def review(shop, rating: int, at=NOW) -> Review:
    subject = visit(shop, at, credit=False)
    assert subject.client is not None
    with freeze_time(at):
        return review_services.create_review(subject.client, subject.pk, rating)


def audience(shop, at, **counts) -> None:
    for kind, count in counts.items():
        ShopDailyStat.objects.create(shop=shop, day=at.date(), kind=kind, count=count)


def moderator():
    return ModeratorFactory(is_staff=True)


def contest(subject, *, accepted: bool) -> None:
    dispute = trust_services.open_dispute(subject.client, subject.pk, "Je ne suis pas venu")
    trust_services.decide_dispute(dispute.pk, accepted=accepted, moderator=moderator())


# ----------------------------------------------------------------------------- jeu connu
def test_the_dashboard_of_a_known_data_set(shop):
    audience(shop, NOW, view=5, call=2)
    audience(shop, FIRST, view=3, whatsapp=1)
    audience(shop, FIRST - SECOND, view=7, call=1, whatsapp=4)
    audience(shop, PREVIOUS_FIRST - SECOND, view=100)
    regular, former = make_client(), make_client()
    visit(shop, NOW, regular)
    visit(shop, FIRST, regular)
    visit(shop, FIRST - SECOND, former)
    visit(shop, PREVIOUS_FIRST, former)
    visit(shop, NOW - timedelta(days=1))
    review(shop, 5)
    review(shop, 4, NOW - timedelta(days=2))
    review(shop, 4, NOW - timedelta(days=3))
    review(shop, 2, PREVIOUS_FIRST + SECOND)

    assert week(shop) == {
        "period": {
            "from": "2026-06-09",
            "to": "2026-06-15",
            "view": 8,
            "call": 2,
            "whatsapp": 1,
            "transactions": 6,
            "reviews": 3,
            "review_average": 4.33,
            "loyal_customers": 1,
        },
        "previous": {
            "from": "2026-06-02",
            "to": "2026-06-08",
            "view": 7,
            "call": 1,
            "whatsapp": 4,
            "transactions": 3,
            "reviews": 1,
            "review_average": 2.0,
            "loyal_customers": 1,
        },
        "rating_average": 3.75,
        "rating_count": 4,
    }


def test_the_answer_is_private(shop):
    response = client_for(shop.owner).get(url(shop))
    assert response["Cache-Control"] == "private, no-store"


def test_a_new_shop_without_program_has_empty_figures():
    empty = {
        "view": 0,
        "call": 0,
        "whatsapp": 0,
        "transactions": 0,
        "reviews": 0,
        "review_average": None,
        "loyal_customers": None,
    }
    body = week(make_shop())
    assert body["period"] == {"from": "2026-06-09", "to": "2026-06-15", **empty}
    assert body["previous"] == {"from": "2026-06-02", "to": "2026-06-08", **empty}
    assert (body["rating_average"], body["rating_count"]) == (None, 0)


# ------------------------------------------------------------------------------ périodes
@pytest.mark.parametrize(
    ("at", "current", "previous"),
    [
        (NOW, 1, 0),
        (FIRST, 1, 0),
        (FIRST - SECOND, 0, 1),
        (PREVIOUS_FIRST, 0, 1),
        (PREVIOUS_FIRST - SECOND, 0, 0),
    ],
)
def test_the_periods_start_at_midnight_utc(shop, at, current, previous):
    review(shop, 4, at)
    audience(shop, at, view=1)
    body = week(shop)
    for key in ("view", "transactions", "reviews"):
        assert (body["period"][key], body["previous"][key]) == (current, previous), key


def test_the_last_second_of_today_belongs_to_the_period(shop):
    visit(shop, datetime(2026, 6, 15, 23, 59, 59, tzinfo=UTC))
    visit(shop, datetime(2026, 6, 16, tzinfo=UTC))  # demain : jamais compté
    assert week(shop)["period"]["transactions"] == 1


@pytest.mark.parametrize(
    ("query", "first", "previous"),
    [
        ({}, "2026-05-17", ("2026-04-17", "2026-05-16")),
        ({"days": ""}, "2026-05-17", ("2026-04-17", "2026-05-16")),  # vide : absent, comme `stats/`
        ({"days": 1}, "2026-06-15", ("2026-06-14", "2026-06-14")),
        ({"days": 90}, "2026-03-18", ("2025-12-18", "2026-03-17")),
    ],
)
def test_the_length_of_the_period(shop, query, first, previous):
    body = read(shop, **query)
    assert (body["period"]["from"], body["period"]["to"]) == (first, TODAY.isoformat())
    assert (body["previous"]["from"], body["previous"]["to"]) == previous


@pytest.mark.parametrize("days", ["0", "91", "-1", "sept", "1.5"])
def test_an_invalid_length_is_refused(shop, days):
    response = client_for(shop.owner).get(url(shop), {"days": days})
    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"
    assert "days" in response.json()["details"]


# --------------------------------------------------------------------------- transactions
def test_only_confirmed_visits_are_counted(shop):
    for status in ("pending", "expired"):
        Transaction.objects.create(shop=shop, method="sms", status=status, day=TODAY)
    visit(shop)
    assert week(shop)["period"]["transactions"] == 1


def test_a_visit_is_dated_by_its_confirmation_not_its_creation(shop):
    Transaction.objects.create(
        shop=shop,
        method="sms",
        status="confirmed",
        day=TODAY,
        created_at=FIRST - timedelta(days=1),
        confirmed_at=FIRST,
    )
    body = week(shop)
    assert (body["period"]["transactions"], body["previous"]["transactions"]) == (1, 0)


def test_a_disputed_visit_counts_until_it_is_cancelled(shop):
    client = make_client()
    visit(shop, NOW - timedelta(days=1), client)
    subject = visit(shop, NOW, client)
    dispute = trust_services.open_dispute(client, subject.pk, "Pas venu")
    before = week(shop)["period"]
    assert (before["transactions"], before["loyal_customers"]) == (2, 1)

    trust_services.decide_dispute(dispute.pk, accepted=True, moderator=moderator())
    events.on_transaction_cancelled("evt", payload(subject))
    after = week(shop)["period"]
    assert (after["transactions"], after["loyal_customers"]) == (1, 0)


def test_a_rejected_dispute_changes_nothing(shop):
    contest(visit(shop), accepted=False)
    assert week(shop)["period"]["transactions"] == 1


# ----------------------------------------------------------------------------------- avis
def test_a_hidden_review_is_not_counted_until_restored(shop):
    review(shop, 5)
    bad = review(shop, 1)
    staff = moderator()

    report_services.hide_review(staff, bad.pk)
    body = week(shop)
    assert (body["period"]["reviews"], body["period"]["review_average"]) == (1, 5.0)
    assert (body["rating_average"], body["rating_count"]) == (5.0, 1)

    report_services.restore_review(staff, bad.pk)
    body = week(shop)
    assert (body["period"]["reviews"], body["period"]["review_average"]) == (2, 3.0)
    assert (body["rating_average"], body["rating_count"]) == (3.0, 2)


@pytest.mark.parametrize(("status", "counted"), [("reported", 1), ("withdrawn", 0)])
def test_a_reported_review_stays_counted_a_withdrawn_one_does_not(shop, status, counted):
    Review.objects.filter(pk=review(shop, 3).pk).update(status=status)
    assert week(shop)["period"]["reviews"] == counted


# -------------------------------------------------------------------------- clients fidèles
def test_one_visit_does_not_make_a_loyal_customer(shop):
    visit(shop)
    assert week(shop)["period"]["loyal_customers"] == 0


def test_an_old_first_visit_counts_towards_loyalty(shop):
    client = make_client()
    visit(shop, NOW - timedelta(days=200), client)
    visit(shop, NOW, client)
    body = week(shop)
    assert (body["period"]["loyal_customers"], body["previous"]["loyal_customers"]) == (1, 0)


def test_a_loyal_customer_must_have_come_during_the_period(shop):
    client = make_client()
    visit(shop, PREVIOUS_FIRST - SECOND, client)
    visit(shop, PREVIOUS_FIRST - timedelta(days=3), client)
    body = week(shop)
    assert (body["period"]["loyal_customers"], body["previous"]["loyal_customers"]) == (0, 0)


def test_the_previous_period_ignores_later_visits(shop):
    client = make_client()
    visit(shop, FIRST - SECOND, client)
    visit(shop, NOW, client)
    body = week(shop)
    assert (body["period"]["loyal_customers"], body["previous"]["loyal_customers"]) == (1, 0)


def test_a_customer_without_account_can_be_loyal(shop):
    visit(shop, NOW - timedelta(days=1), phone_hash=HASH)
    visit(shop, NOW, phone_hash=HASH)
    assert week(shop)["period"]["loyal_customers"] == 1


def test_a_deleted_account_leaves_the_loyal_customers_but_not_the_history(shop):
    client = make_client()
    visit(shop, NOW - timedelta(days=1), client)
    visit(shop, NOW, client)
    account_services.anonymize_account(client)
    body = week(shop)["period"]
    assert (body["loyal_customers"], body["transactions"]) == (0, 2)


def test_a_stopped_program_keeps_its_loyal_customers(shop):
    client = make_client()
    visit(shop, NOW - timedelta(days=1), client)
    visit(shop, NOW, client)
    shop.loyalty_programs.get().transition_to("stopped")
    assert week(shop)["period"]["loyal_customers"] == 1


def test_the_program_of_another_shop_does_not_count(shop):
    without = make_shop()  # `shop`, elle, a un programme
    body = week(without)
    assert body["period"]["loyal_customers"] is None
    assert body["previous"]["loyal_customers"] is None
    assert week(shop)["period"]["loyal_customers"] == 0


# -------------------------------------------------------------------------------- isolement
def test_each_owner_reads_only_their_shop(shop):
    other = make_shop()
    make_program(other)
    client = make_client()
    for target, ratings in ((shop, [5]), (other, [1, 1])):
        audience(target, NOW, view=len(ratings), call=len(ratings), whatsapp=len(ratings))
        for rating in ratings:
            review(target, rating)
    visit(other, NOW - timedelta(days=1), client)
    visit(other, NOW - timedelta(days=2), client)
    visit(shop, NOW - timedelta(days=1), client)

    mine = week(shop)
    assert mine["period"] == {
        "from": "2026-06-09",
        "to": "2026-06-15",
        "view": 1,
        "call": 1,
        "whatsapp": 1,
        "transactions": 2,
        "reviews": 1,
        "review_average": 5.0,
        "loyal_customers": 0,
    }
    assert (mine["rating_average"], mine["rating_count"]) == (5.0, 1)
    theirs = week(other)["period"]
    assert (theirs["transactions"], theirs["reviews"], theirs["loyal_customers"]) == (4, 2, 1)


def test_no_customer_is_designated(shop):
    client = UserFactory(verified=True)
    User.objects.filter(pk=client.pk).update(full_name="Mariama Diallo")
    visit(shop, NOW - timedelta(days=1), client)
    visit(shop, NOW, client)
    text = client_for(shop.owner).get(url(shop)).content.decode()
    for secret in ("Mariama", client.phone[-6:], client.phone_hash):
        assert secret not in text


def test_anonymous_is_refused(shop):
    assert client_for(None).get(url(shop)).status_code == 401


@pytest.mark.parametrize("who", ["client", "other_owner", "moderator", "admin"])
def test_nobody_else_can_read_the_dashboard(shop, who):
    user = {
        "client": make_client,
        "other_owner": lambda: make_shop().owner,
        "moderator": moderator,
        "admin": lambda: UserFactory(role=User.Role.ADMIN, is_staff=True),
    }[who]()
    response = client_for(user).get(url(shop))
    assert (response.status_code, response.json()["code"]) == (403, "not_owner")


@pytest.mark.parametrize("state", ["active", "registered", "suspended", "closed", "disabled"])
@pytest.mark.parametrize("who", ["owner", "third", "anonymous"])
def test_the_access_rule_is_the_one_of_the_stats(shop, state, who):
    if state == "disabled":
        User.objects.filter(pk=shop.owner_id).update(is_active=False)
    elif state != "active":
        Shop.objects.filter(pk=shop.pk).update(status=state)
    user = {"owner": shop.owner, "third": make_client(), "anonymous": None}[who]

    def answer(path):
        response = client_for(user).get(path)
        return response.status_code, response.json().get("code")

    assert answer(url(shop)) == answer(f"/api/v1/shops/{shop.pk}/stats/")


def test_the_route_is_rate_limited(shop, settings):
    settings.API_THROTTLE_USER_PER_MINUTE = 2
    client = client_for(shop.owner)
    assert [client.get(url(shop)).status_code for _ in range(2)] == [200, 200]
    response = client.get(url(shop))
    assert (response.status_code, response.json()["code"]) == (429, "rate_limited")
    assert int(response["Retry-After"]) > 0


def test_an_unknown_shop_is_not_found(shop):
    response = client_for(shop.owner).get("/api/v1/shops/999999/dashboard/")
    assert (response.status_code, response.json()["code"]) == (404, "not_found")


# ----------------------------------------------------------------------------------- coût
def test_the_number_of_queries_does_not_grow_with_the_data(shop, django_assert_num_queries):
    visit(shop)
    with django_assert_num_queries(8):
        week(shop)
    client = make_client()
    for ago in range(1, 12):
        visit(shop, NOW - timedelta(days=ago), client)
        review(shop, 4, NOW - timedelta(days=ago))
        audience(shop, NOW - timedelta(days=ago), view=1, call=1)
    with django_assert_num_queries(8):
        week(shop)
