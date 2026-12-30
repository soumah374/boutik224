"""BE-035 : signalements d'un avis, d'une annonce ou d'une vitrine, et modération des avis."""

from decimal import Decimal
from threading import Thread

import pytest
import redis
from django.db import connection, transaction

from apps.accounts.models import User
from apps.accounts.services import anonymize_account
from apps.core.exceptions import DomainError
from apps.listings.models import Listing
from apps.listings.tests.factories import ListingFactory
from apps.shops.models import Shop
from apps.trust import report_services, review_services, services
from apps.trust.errors import (
    InvalidReviewTransitionError,
    ModerationForbiddenError,
    ReviewNotFoundError,
)
from apps.trust.models import Report, Review

from .factories import ConfirmedTransactionFactory
from .helpers import client_for, make_client, make_shop

pytestmark = pytest.mark.django_db

URL = "/api/v1/reports/"


@pytest.fixture
def review():
    visit = ConfirmedTransactionFactory()
    return review_services.create_review(visit.client, visit.pk, 1, "Travail bâclé")


@pytest.fixture
def listing():
    created = ListingFactory(shop=make_shop())
    Listing.objects.filter(pk=created.pk).update(status="published")
    return created


@pytest.fixture
def moderator():
    user = make_client()
    User.objects.filter(pk=user.pk).update(is_staff=True, role=User.Role.MODERATOR)
    return User.objects.get(pk=user.pk)


def send(user, target, target_id, reason="offensive", **fields):
    body = {"target": target, "target_id": target_id, "reason": reason, **fields}
    return client_for(user).post(URL, body, format="json")


def refusal(response) -> tuple[int, str]:
    return response.status_code, response.json()["code"]


def public_ids(shop) -> list[int]:
    page = client_for(None).get(f"/api/v1/shops/{shop.pk}/reviews/").json()
    return [item["id"] for item in page["results"]]


def rating_of(shop):
    row = Shop.objects.get(pk=shop.pk)
    return row.rating_average, row.rating_count


# ------------------------------------------------------------------------------ signalement
@pytest.mark.parametrize("target", ["review", "listing", "shop"])
def test_a_report_creates_an_entry_to_moderate(target, review, listing):
    target_id = {"review": review.pk, "listing": listing.pk, "shop": listing.shop_id}[target]
    reporter = make_client()

    response = send(reporter, target, target_id, details="  Insultes ")

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"id", "target", "target_id", "reason", "created_at"}
    entry = Report.objects.get()
    assert (entry.reporter, entry.status, entry.details) == (reporter, "open", "Insultes")
    assert (entry.target, entry.target_id, entry.reason) == (target, target_id, "offensive")


def test_a_user_reports_the_same_thing_only_once(review, listing):
    reporter = make_client()
    send(reporter, "review", review.pk)

    assert refusal(send(reporter, "review", review.pk, "spam")) == (409, "already_reported")
    assert send(make_client(), "review", review.pk).status_code == 201
    assert send(reporter, "listing", listing.pk).status_code == 201
    assert Report.objects.count() == 3


def test_a_decided_report_cannot_be_sent_again(review, moderator):
    reporter = make_client()
    send(reporter, "review", review.pk)
    report_services.keep_review(moderator, review.pk)
    assert refusal(send(reporter, "review", review.pk)) == (409, "already_reported")


def test_nobody_reports_their_own_content(review, listing):
    author = review.transaction.client
    assert refusal(send(author, "review", review.pk)) == (403, "own_content")
    assert refusal(send(listing.shop.owner, "listing", listing.pk)) == (403, "own_content")
    assert refusal(send(listing.shop.owner, "shop", listing.shop_id)) == (403, "own_content")
    # Un professionnel peut signaler un avis reçu.
    assert send(review.shop.owner, "review", review.pk).status_code == 201


def test_only_what_is_public_can_be_reported(review, listing, moderator):
    report_services.hide_review(moderator, review.pk)
    draft = ListingFactory(shop=listing.shop)
    hidden = make_shop()
    visit = ConfirmedTransactionFactory(shop=hidden)
    in_hidden_shop = review_services.create_review(visit.client, visit.pk, 2)
    Shop.objects.filter(pk=hidden.pk).update(status="suspended")
    user = make_client()

    refused = [
        send(user, "review", review.pk),
        send(user, "review", in_hidden_shop.pk),
        send(user, "review", 999_999),
        send(user, "listing", draft.pk),
        send(user, "shop", hidden.pk),
        send(user, "shop", 2**70),
    ]

    assert [refusal(item) for item in refused] == [(404, "not_found")] * 6
    assert not Report.objects.exists()


@pytest.mark.parametrize(
    "fields",
    [
        {"target": "user"},
        {"reason": "autre chose"},
        {"details": "a" * 501},
        {"target_id": "abc"},
        {"target_id": 0},
    ],
)
def test_an_invalid_report_is_refused(review, fields):
    body = {"target": "review", "target_id": review.pk, "reason": "spam", **fields}
    response = client_for(make_client()).post(URL, body, format="json")
    assert refusal(response) == (400, "validation_error")


def test_reporting_requires_a_live_account(review):
    user = make_client()
    User.objects.filter(pk=user.pk).update(is_active=False)
    assert send(None, "review", review.pk).status_code == 401
    assert refusal(send(user, "review", review.pk)) == (403, "account_unavailable")


def test_reports_are_limited_per_day(settings, review, listing):
    settings.REPORT_DAILY_LIMIT = 2
    user = make_client()
    send(user, "review", review.pk)
    send(user, "listing", listing.pk)
    assert refusal(send(user, "shop", listing.shop_id)) == (429, "rate_limited")
    assert send(make_client(), "shop", listing.shop_id).status_code == 201


def test_without_redis_a_report_is_still_accepted(review, monkeypatch):
    def down(*args, **kwargs):
        raise redis.ConnectionError("down")

    monkeypatch.setattr(report_services, "hit", down)
    assert send(make_client(), "review", review.pk).status_code == 201


# ------------------------------------------------------------------------- états de l'avis
def test_a_reported_review_stays_visible_until_the_decision(review):
    """Décision du 2026-12-30 : sinon un commerçant masquerait un avis en le signalant."""
    send(review.shop.owner, "review", review.pk)

    review.refresh_from_db()
    assert review.status == "reported"
    assert public_ids(review.shop) == [review.pk]
    assert rating_of(review.shop) == (Decimal("1.00"), 1)
    reply = client_for(review.shop.owner).put(
        f"/api/v1/shops/{review.shop_id}/reviews/{review.pk}/reply/",
        {"text": "Désolé."},
        format="json",
    )
    assert reply.status_code == 200


def test_a_hidden_review_disappears_and_no_longer_counts(review, moderator):
    send(make_client(), "review", review.pk)
    send(make_client(), "review", review.pk)

    report_services.hide_review(moderator, review.pk)

    review.refresh_from_db()
    assert review.status == "hidden"
    assert public_ids(review.shop) == []
    assert rating_of(review.shop) == (None, 0)
    decided = set(Report.objects.values_list("status", "decided_by"))
    assert decided == {("upheld", moderator.pk)}
    assert not Report.objects.filter(decided_at__isnull=True).exists()


def test_a_kept_review_is_published_again(review, moderator):
    send(make_client(), "review", review.pk)
    report_services.keep_review(moderator, review.pk)

    review.refresh_from_db()
    assert (review.status, Report.objects.get().status) == ("published", "dismissed")
    assert send(make_client(), "review", review.pk).status_code == 201


def test_a_hidden_review_can_be_restored(review, moderator):
    report_services.hide_review(moderator, review.pk)
    report_services.restore_review(moderator, review.pk)
    assert public_ids(review.shop) == [review.pk]
    assert rating_of(review.shop) == (Decimal("1.00"), 1)


def test_the_author_of_a_hidden_review_cannot_write_another(review, moderator):
    report_services.hide_review(moderator, review.pk)
    response = client_for(review.transaction.client).post(
        "/api/v1/reviews/", {"transaction_id": review.transaction_id, "rating": 1}, format="json"
    )
    assert refusal(response) == (409, "review_exists")


@pytest.mark.parametrize(
    ("start", "action"),
    [
        ("published", "keep_review"),
        ("published", "restore_review"),
        ("reported", "restore_review"),
        ("hidden", "hide_review"),
        ("hidden", "keep_review"),
        ("withdrawn", "hide_review"),
        ("withdrawn", "keep_review"),
        ("withdrawn", "restore_review"),
    ],
)
def test_forbidden_transitions(review, moderator, start, action):
    Review.objects.filter(pk=review.pk).update(status=start)
    with pytest.raises(InvalidReviewTransitionError):
        getattr(report_services, action)(moderator, review.pk)
    review.refresh_from_db()
    assert review.status == start


def test_only_the_team_decides(review, moderator):
    for actor in (make_client(), review.shop.owner):
        with pytest.raises(ModerationForbiddenError):
            report_services.hide_review(actor, review.pk)
        with pytest.raises(ModerationForbiddenError):
            report_services.settle_reports(actor, "shop", review.shop_id, upheld=True)
    with pytest.raises(ReviewNotFoundError):
        report_services.hide_review(moderator, 999_999)


def test_a_cancelled_visit_withdraws_a_reported_review_and_closes_its_reports(review, moderator):
    send(make_client(), "review", review.pk)
    dispute = services.open_dispute(review.transaction.client, review.transaction_id, "Erreur")

    services.decide_dispute(dispute.pk, accepted=True, moderator=moderator)

    review.refresh_from_db()
    assert (review.status, Report.objects.get().status) == ("withdrawn", "obsolete")
    assert rating_of(review.shop) == (None, 0)


def test_the_reports_of_a_listing_or_a_shop_are_settled_together(listing, moderator):
    for _ in range(2):
        send(make_client(), "listing", listing.pk)
    send(make_client(), "shop", listing.shop_id)
    assert report_services.open_reports().count() == 3

    assert report_services.settle_reports(moderator, "listing", listing.pk, upheld=True) == 2

    assert [entry.target for entry in report_services.open_reports()] == ["shop"]
    assert report_services.settle_reports(moderator, "listing", listing.pk, upheld=False) == 0


# --------------------------------------------------------------------- données personnelles
def test_deleting_the_reporter_erases_the_explanations(review):
    reporter = make_client()
    send(reporter, "review", review.pk, details="Je m'appelle Aïssatou")
    anonymize_account(reporter)
    entry = Report.objects.get()
    assert (entry.details, entry.status) == ("", "open")


# ------------------------------------------------------------------------------ concurrence
@pytest.mark.django_db(transaction=True)
def test_a_report_waits_for_a_decision_in_progress(moderator):
    """Sans verrou, le signalement remettrait en ligne un avis en train d'être masqué."""
    visit = ConfirmedTransactionFactory()
    review = review_services.create_review(visit.client, visit.pk, 1)
    reporter, outcome = make_client(), []

    def work():
        try:
            outcome.append(send(reporter, "review", review.pk).status_code)
        finally:
            connection.close()

    thread = Thread(target=work)
    with transaction.atomic():
        report_services.hide_review(moderator, review.pk)
        thread.start()
        thread.join(timeout=1)
        assert thread.is_alive()
    thread.join(timeout=10)

    review.refresh_from_db()
    assert (outcome, review.status) == ([404], "hidden")


# --------------------------------------------------------------- gardes relevées par la QA
def accept_dispute(review, moderator):
    dispute = services.open_dispute(review.transaction.client, review.transaction_id, "Erreur")
    services.decide_dispute(dispute.pk, accepted=True, moderator=moderator)


def test_the_reports_of_a_review_are_not_settled_without_a_decision_on_it(review, moderator):
    """Sinon l'avis resterait signalé et visible, sans plus rien dans la file."""
    send(make_client(), "review", review.pk)
    with pytest.raises(ValueError, match="hide_review"):
        report_services.settle_reports(moderator, "review", review.pk, upheld=True)
    assert report_services.open_reports().count() == 1


def test_the_visit_of_a_hidden_review_can_still_be_cancelled(review, moderator):
    report_services.hide_review(moderator, review.pk)
    accept_dispute(review, moderator)
    review.refresh_from_db()
    assert review.status == "withdrawn"


def test_a_cancellation_closes_only_the_open_reports_of_the_review(review, moderator):
    decided, waiting = make_client(), make_client()
    send(decided, "review", review.pk)
    report_services.keep_review(moderator, review.pk)
    send(waiting, "review", review.pk)
    # Même identifiant, autre type de contenu.
    other = Report.objects.create(
        reporter=waiting, target="listing", target_id=review.pk, reason="spam"
    )
    accept_dispute(review, moderator)

    assert Report.objects.get(reporter=decided).status == "dismissed"
    assert Report.objects.get(reporter=waiting, target="review").status == "obsolete"
    other.refresh_from_db()
    assert other.status == "open"


def test_a_decision_closes_only_the_reports_of_its_target(review, moderator):
    other = Report.objects.create(
        reporter=make_client(), target="listing", target_id=review.pk, reason="spam"
    )
    send(make_client(), "review", review.pk)
    report_services.hide_review(moderator, review.pk)
    other.refresh_from_db()
    assert other.status == "open"


def test_a_disabled_member_of_the_team_no_longer_decides(review, moderator):
    User.objects.filter(pk=moderator.pk).update(is_active=False)
    moderator.refresh_from_db()
    with pytest.raises(ModerationForbiddenError):
        report_services.hide_review(moderator, review.pk)


def test_phone_numbers_are_masked_in_the_explanations(review):
    send(make_client(), "review", review.pk, details="Appelez le 622 12 34 56")
    assert "34 56" not in Report.objects.get().details


def test_deleting_a_reporter_keeps_the_explanations_of_the_others(review):
    leaving, staying = make_client(), make_client()
    for user in (leaving, staying):
        send(user, "review", review.pk, details="Insultes")
    anonymize_account(leaving)
    assert Report.objects.get(reporter=staying).details == "Insultes"


def start(action) -> tuple[Thread, list]:
    outcome: list = []

    def work():
        try:
            action()
            outcome.append("ok")
        except DomainError as error:
            outcome.append(error.code)
        finally:
            connection.close()

    thread = Thread(target=work)
    thread.start()
    thread.join(timeout=1)
    return thread, outcome


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("before", "action", "status"),
    [
        ("reported", "hide_review", "hidden"),
        ("reported", "keep_review", "published"),
        ("hidden", "restore_review", "published"),
    ],
)
def test_each_decision_opens_its_own_transaction(moderator, before, action, status):
    visit = ConfirmedTransactionFactory()
    review = review_services.create_review(visit.client, visit.pk, 1)
    Review.objects.filter(pk=review.pk).update(status=before)
    getattr(report_services, action)(moderator, review.pk)
    review.refresh_from_db()
    assert review.status == status


@pytest.mark.django_db(transaction=True)
def test_a_decision_waits_for_another_review_of_the_shop(moderator):
    shop = make_shop()
    first, second = (ConfirmedTransactionFactory(shop=shop) for _ in range(2))
    review = review_services.create_review(first.client, first.pk, 1)

    with transaction.atomic():
        review_services.create_review(second.client, second.pk, 5)
        thread, outcome = start(lambda: report_services.hide_review(moderator, review.pk))
        assert thread.is_alive(), "la décision n'a pas attendu l'avis en cours"
    thread.join(timeout=10)

    assert outcome == ["ok"]
    assert rating_of(shop) == (Decimal("5.00"), 1)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("withdrawn", [False, True])
def test_a_decision_waits_for_a_report_in_progress(moderator, withdrawn):
    """Le signalement ne verrouille que l'avis : sans ce verrou, il resterait ouvert."""
    visit = ConfirmedTransactionFactory()
    review = review_services.create_review(visit.client, visit.pk, 1)
    dispute = services.open_dispute(visit.client, visit.pk, "Erreur")

    def decide():
        if withdrawn:
            services.decide_dispute(dispute.pk, accepted=True, moderator=moderator)
        else:
            report_services.hide_review(moderator, review.pk)

    with transaction.atomic():
        report_services.report(make_client(), "review", review.pk, "spam")
        thread, outcome = start(decide)
        assert thread.is_alive(), "la décision n'a pas attendu le signalement"
    thread.join(timeout=10)

    assert outcome == ["ok"]
    assert not report_services.open_reports().exists()


@pytest.mark.django_db(transaction=True)
def test_a_report_waits_for_the_deletion_of_its_author():
    visit = ConfirmedTransactionFactory()
    review = review_services.create_review(visit.client, visit.pk, 1)
    reporter = make_client()
    with transaction.atomic():
        anonymize_account(User.objects.get(pk=reporter.pk))
        thread, outcome = start(
            lambda: report_services.report(reporter, "review", review.pk, "spam", "Awa")
        )
        assert thread.is_alive()
    thread.join(timeout=10)
    assert outcome == ["account_unavailable"]
    assert not Report.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_a_decision_reads_the_review_after_the_report_in_progress(moderator):
    """Sans verrou, « garder l'avis » le lirait encore publié et serait refusé."""
    visit = ConfirmedTransactionFactory()
    review = review_services.create_review(visit.client, visit.pk, 1)
    with transaction.atomic():
        report_services.report(make_client(), "review", review.pk, "spam")
        thread, outcome = start(lambda: report_services.keep_review(moderator, review.pk))
        assert thread.is_alive()
    thread.join(timeout=10)
    assert outcome == ["ok"]
    assert not report_services.open_reports().exists()
