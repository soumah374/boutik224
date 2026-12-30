"""Modération (BE-063) : file, décisions, trace, message à l'auteur, droits."""

import pytest
from django.db import transaction

from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from apps.backoffice import services
from apps.backoffice.models import ModerationAction
from apps.core.events import handlers_for
from apps.core.models import OutboxEvent
from apps.core.notifications.models import Notification
from apps.listings.models import Listing
from apps.listings.tests.factories import ListingFactory
from apps.shops.models import Shop
from apps.shops.tests.test_realizations_concurrency import in_thread
from apps.trust import report_services, review_services
from apps.trust import services as trust_services
from apps.trust.models import Dispute, Report, Review, Transaction
from apps.trust.tests.factories import ConfirmedTransactionFactory
from apps.trust.tests.helpers import client_for, make_client, make_shop

pytestmark = pytest.mark.django_db(transaction=True)

BASE = "/api/v1/backoffice/moderation/"
QUEUE, ACTIONS, DISPUTES = f"{BASE}reports/", f"{BASE}actions/", f"{BASE}disputes/"
NOTE = "Vérifié avec le responsable."


@pytest.fixture
def moderator():
    return UserFactory(role=User.Role.MODERATOR, is_staff=True)


def published_listing(shop=None):
    listing = ListingFactory(shop=shop or make_shop())
    listing.transition_to("processing", "owner")
    listing.transition_to("published", "system")
    return listing


def make_review(rating=1):
    visit = ConfirmedTransactionFactory()
    return review_services.create_review(visit.client, visit.pk, rating, "Travail bâclé")


def make_dispute():
    visit = ConfirmedTransactionFactory()
    return trust_services.open_dispute(visit.client, visit.pk, "Je ne suis jamais venu")


def flag(target: str, target_id: int, reason: str = "spam", details: str = "") -> Report:
    return report_services.report(make_client(), target, target_id, reason, details)


def content_url(target: str, target_id: int) -> str:
    return f"{BASE}contents/{target}/{target_id}/"


def act(user, target: str, target_id: int, action: str, **extra):
    body = {"target": target, "target_id": target_id, "action": action, "note": NOTE}
    if action in ("hide", "suspend"):
        body["reason"] = "offensive"
    return client_for(user).post(ACTIONS, {**body, **extra}, format="json")


def decide(user, dispute: Dispute, accepted: bool, **extra):
    url = f"{DISPUTES}{dispute.pk}/decision/"
    return client_for(user).post(url, {"accepted": accepted, "note": NOTE, **extra}, format="json")


def deliver() -> None:
    for event in OutboxEvent.objects.filter(event_type=services.ACTION_TAKEN):
        for handler in handlers_for(event.event_type):  # par le registre, comme le worker
            handler(str(event.pk), event.payload)


def results(response) -> list[dict]:
    assert response.status_code == 200, response.json()
    return response.json()["results"]


# ------------------------------------------------------------------------------------ droits
def test_only_the_team_can_moderate():
    review = make_review()
    dispute = make_dispute()
    outsiders = [
        make_client(),
        review.shop.owner,
        UserFactory(role=User.Role.CLIENT, is_staff=True),
    ]
    urls = [QUEUE, ACTIONS, DISPUTES, content_url("review", review.pk)]
    for user in outsiders:
        assert {client_for(user).get(url).status_code for url in urls} == {403}
        assert act(user, "review", review.pk, "hide").status_code == 403
        assert decide(user, dispute, True).status_code == 403
    assert {client_for().get(url).status_code for url in urls} == {401}
    assert act(None, "review", review.pk, "hide").status_code == 401
    assert not ModerationAction.objects.exists()


def test_an_administrator_can_moderate():
    admin = UserFactory(role=User.Role.ADMIN, is_staff=True)
    assert client_for(admin).get(QUEUE).status_code == 200


@pytest.mark.parametrize("fields", [{"is_staff": False}, {"is_staff": True, "is_active": False}])
def test_a_role_alone_or_a_disabled_account_is_not_enough(fields):
    user = UserFactory(role=User.Role.MODERATOR, is_staff=True)
    User.objects.filter(pk=user.pk).update(**fields)
    user.refresh_from_db()
    assert client_for(user).get(QUEUE).status_code == 403


# -------------------------------------------------------------------------------------- file
@pytest.mark.parametrize("url", [QUEUE, ACTIONS, DISPUTES])
@pytest.mark.parametrize("cursor", ["cD1hYmM=", "illisible"])
def test_an_unusable_cursor_is_not_an_error_500(moderator, url, cursor):
    flag("shop", make_shop().pk)
    assert client_for(moderator).get(url, {"cursor": cursor}).status_code == 404


def test_the_queue_groups_open_reports_by_content(moderator):
    review, listing, shop = make_review(), published_listing(), make_shop()
    flag("review", review.pk, "offensive", "Il m'insulte")
    flag("listing", listing.pk, "fake")
    flag("review", review.pk, "privacy")
    flag("shop", shop.pk, "spam")

    rows = results(client_for(moderator).get(QUEUE))
    assert [(r["target"], r["target_id"], r["report_count"]) for r in rows] == [
        ("review", review.pk, 2),
        ("listing", listing.pk, 1),
        ("shop", shop.pk, 1),
    ]
    assert rows[0]["reasons"] == ["offensive", "privacy"]
    assert rows[0]["content"]["text"] == "Travail bâclé"
    assert rows[1]["content"]["title"] == listing.title
    assert rows[2]["content"]["title"] == shop.name

    only = results(client_for(moderator).get(QUEUE, {"target": "listing"}))
    assert [r["target_id"] for r in only] == [listing.pk]
    assert client_for(moderator).get(QUEUE, {"target": "autre"}).status_code == 400


def test_the_queue_is_paginated_and_empties_with_decisions(moderator):
    shops = [make_shop() for _ in range(3)]
    for shop in shops:
        flag("shop", shop.pk)
    first = client_for(moderator).get(QUEUE, {"limit": 2}).json()
    second = client_for(moderator).get(first["next"]).json()
    seen = [r["target_id"] for r in first["results"] + second["results"]]
    assert seen == [shop.pk for shop in shops]
    assert second["next"] is None

    act(moderator, "shop", shops[0].pk, "keep")
    assert len(results(client_for(moderator).get(QUEUE))) == 2


def test_the_queue_costs_a_constant_number_of_queries(moderator, django_assert_max_num_queries):
    for _ in range(3):
        flag("shop", make_shop().pk)
        flag("listing", published_listing().pk)
        flag("review", make_review().pk)
    with django_assert_max_num_queries(12):
        assert len(results(client_for(moderator).get(QUEUE))) == 9


def test_a_content_shows_its_reports_and_history_without_the_reporter(moderator):
    review = make_review()
    report = flag("review", review.pk, "offensive", "Il m'insulte")
    act(moderator, "review", review.pk, "hide")

    body = client_for(moderator).get(content_url("review", review.pk)).json()
    assert body["content"]["status"] == "hidden"
    assert [(r["reason"], r["details"], r["status"]) for r in body["reports"]] == [
        ("offensive", "Il m'insulte", "upheld")
    ]
    assert [(a["action"], a["note"], a["moderator_id"]) for a in body["actions"]] == [
        ("hide", NOTE, moderator.pk)
    ]
    assert "reporter" not in str(body)
    assert str(report.reporter.phone) not in str(body)


def test_a_content_never_published_or_unknown_is_not_shown(moderator):
    client = client_for(moderator)
    assert client.get(content_url("listing", ListingFactory().pk)).status_code == 404
    for target in ("listing", "shop", "review"):
        assert client.get(content_url(target, 999_999)).status_code == 404
    assert client.get(content_url("dispute", 1)).status_code == 404


# --------------------------------------------------------------------------------- décisions
def test_hiding_then_restoring_a_review(moderator):
    review = make_review()
    flag("review", review.pk)
    response = act(moderator, "review", review.pk, "hide")
    assert response.status_code == 201
    assert response.json()["action"] == "hide"
    assert Review.objects.get().status == "hidden"
    assert Report.objects.get().status == "upheld"
    assert Shop.objects.get(pk=review.shop_id).rating_count == 0

    assert act(moderator, "review", review.pk, "restore").status_code == 201
    assert Review.objects.get().status == "published"
    assert Shop.objects.get(pk=review.shop_id).rating_count == 1


@pytest.mark.parametrize("target", ["listing", "shop"])
def test_suspending_then_reinstating(moderator, target):
    subject = published_listing() if target == "listing" else make_shop()
    visible = "published" if target == "listing" else "active"
    flag(target, subject.pk)
    assert act(moderator, target, subject.pk, "suspend").status_code == 201
    subject.refresh_from_db()
    assert (subject.status, Report.objects.get().status) == ("suspended", "upheld")

    assert act(moderator, target, subject.pk, "restore").status_code == 201
    subject.refresh_from_db()
    assert subject.status == visible


@pytest.mark.parametrize("target", ["review", "listing", "shop"])
def test_keeping_a_content_dismisses_its_reports(moderator, target):
    subject = {"review": make_review, "listing": published_listing, "shop": make_shop}[target]()
    flag(target, subject.pk)
    assert act(moderator, target, subject.pk, "keep").status_code == 201
    assert Report.objects.get().status == "dismissed"
    again = act(moderator, target, subject.pk, "keep")
    assert again.status_code == 409
    assert ModerationAction.objects.count() == 1


def test_reports_on_a_vanished_content_are_closed_as_obsolete(moderator):
    listing = published_listing()
    flag("listing", listing.pk)
    listing.transition_to("archived", "owner")
    Listing.erase_many([listing.pk], "owner")

    row = results(client_for(moderator).get(QUEUE))[0]
    assert (row["target_id"], row["content"]) == (listing.pk, None)
    assert act(moderator, "listing", listing.pk, "keep").status_code == 201
    assert Report.objects.get().status == "obsolete"


def test_keeping_a_content_of_a_suspended_shop_dismisses_its_reports(moderator):
    """« Sans objet » est réservé à un contenu disparu, pas à un contenu hors ligne un temps."""
    listing = published_listing()
    flag("listing", listing.pk)
    act(moderator, "shop", listing.shop_id, "suspend")
    act(moderator, "listing", listing.pk, "keep")
    assert Report.objects.get().status == "dismissed"


def test_keeping_waits_for_a_suspension_in_progress(moderator):
    shop = make_shop()
    flag("shop", shop.pk)
    other = UserFactory(role=User.Role.MODERATOR, is_staff=True)
    codes: list[int] = []
    with transaction.atomic():
        services.moderate(moderator, "shop", shop.pk, "suspend", note=NOTE, reason="spam")
        thread = in_thread(lambda: codes.append(act(other, "shop", shop.pk, "keep").status_code))
        thread.join(timeout=1)
        assert thread.is_alive()
    thread.join(timeout=10)
    assert codes == [409]
    assert Report.objects.get().status == "upheld"


@pytest.mark.parametrize(
    ("target", "action"),
    [("review", "suspend"), ("listing", "hide"), ("shop", "hide"), ("review", "accept")],
)
def test_an_action_that_does_not_fit_the_content_is_refused(moderator, target, action):
    assert act(moderator, target, 1, action).status_code == 400


def test_a_note_is_always_required_and_a_reason_when_removing(moderator):
    shop = make_shop()
    assert act(moderator, "shop", shop.pk, "suspend", note="  ").status_code == 400
    assert act(moderator, "shop", shop.pk, "suspend", reason=None).status_code == 400
    assert act(moderator, "shop", shop.pk, "suspend", reason="autre").status_code == 400
    shop.refresh_from_db()
    assert shop.status == "active"


def test_a_refused_transition_leaves_no_trace(moderator):
    shop = make_shop()
    assert act(moderator, "shop", shop.pk, "restore").status_code == 409
    assert act(moderator, "shop", 999_999, "suspend").status_code == 404
    assert act(moderator, "review", 999_999, "hide").status_code == 404
    assert not ModerationAction.objects.exists()
    assert not OutboxEvent.objects.filter(event_type=services.ACTION_TAKEN).exists()


def test_nobody_moderates_their_own_content():
    owner = UserFactory(role=User.Role.ADMIN, is_staff=True, verified=True)
    shop = make_shop(owner=owner)
    listing = published_listing(shop)
    visit = ConfirmedTransactionFactory(shop=shop)
    review = review_services.create_review(visit.client, visit.pk, 1)
    dispute = trust_services.open_dispute(visit.client, visit.pk, "")
    for target, pk, action in (
        ("shop", shop.pk, "suspend"),
        ("listing", listing.pk, "suspend"),
        ("review", review.pk, "hide"),
    ):
        response = act(owner, target, pk, action)
        assert (response.status_code, response.json()["code"]) == (403, "own_content")
    assert decide(owner, dispute, False).json()["code"] == "own_content"
    assert not ModerationAction.objects.exists()


def test_a_moderator_who_is_also_a_client_decides_nothing_about_their_visits():
    moderator = UserFactory(role=User.Role.MODERATOR, is_staff=True, verified=True)
    visit = ConfirmedTransactionFactory(client=moderator)
    review = review_services.create_review(moderator, visit.pk, 1)
    dispute = trust_services.open_dispute(moderator, visit.pk, "")
    for response in (act(moderator, "review", review.pk, "hide"), decide(moderator, dispute, True)):
        assert (response.status_code, response.json()["code"]) == (403, "own_content")
    dispute.refresh_from_db()
    assert dispute.status == "open"


# ------------------------------------------------------------------------------ contestations
def test_open_disputes_are_listed_oldest_first(moderator):
    first, second = make_dispute(), make_dispute()
    rows = results(client_for(moderator).get(DISPUTES))
    assert [r["id"] for r in rows] == [first.pk, second.pk]
    assert rows[0]["reason"] == "Je ne suis jamais venu"
    assert rows[0]["shop"] == {
        "id": first.transaction.shop_id,
        "name": first.transaction.shop.name,
    }
    assert str(first.transaction.client.phone) not in str(rows)


@pytest.mark.parametrize(
    ("accepted", "status", "visit", "action"),
    [(True, "accepted", "cancelled", "accept"), (False, "rejected", "confirmed", "reject")],
)
def test_deciding_a_dispute(moderator, accepted, status, visit, action):
    dispute = make_dispute()
    assert decide(moderator, dispute, accepted).status_code == 200
    dispute.refresh_from_db()
    assert dispute.status == status
    assert Transaction.objects.get().status == visit
    trace = ModerationAction.objects.get()
    assert (trace.target, trace.target_id, trace.action) == ("dispute", dispute.pk, action)
    assert results(client_for(moderator).get(DISPUTES)) == []

    assert decide(moderator, dispute, accepted).status_code == 409
    assert ModerationAction.objects.count() == 1


def test_an_unknown_dispute_or_a_missing_note(moderator):
    dispute = make_dispute()
    assert decide(moderator, Dispute(pk=999_999), True).status_code == 404
    assert decide(moderator, dispute, True, note="").status_code == 400
    assert decide(moderator, dispute, "oui").status_code == 400


# ------------------------------------------------------------------------------------- trace
def test_every_decision_is_traced(moderator):
    listing, shop = published_listing(), make_shop()
    act(moderator, "listing", listing.pk, "suspend", reason="illegal")
    act(moderator, "shop", shop.pk, "suspend")

    rows = results(client_for(moderator).get(ACTIONS))
    assert [(r["target"], r["action"], r["reason"]) for r in rows] == [
        ("shop", "suspend", "offensive"),
        ("listing", "suspend", "illegal"),
    ]
    assert {(r["note"], r["moderator_id"]) for r in rows} == {(NOTE, moderator.pk)}
    one = client_for(moderator).get(ACTIONS, {"target": "listing", "target_id": listing.pk})
    assert len(results(one)) == 1
    assert client_for(moderator).get(ACTIONS, {"target_id": "abc"}).status_code == 400


def test_a_trace_can_be_neither_changed_nor_deleted(moderator):
    act(moderator, "shop", make_shop().pk, "suspend")
    trace = ModerationAction.objects.get()
    trace.note = "Autre"
    for forbidden in (trace.save, trace.delete):
        with pytest.raises(TypeError):
            forbidden()
    assert client_for(moderator).delete(f"{ACTIONS}{trace.pk}/").status_code == 404


# ------------------------------------------------------------------------- message à l'auteur
def test_the_author_is_told_once_with_the_reason(moderator):
    listing = published_listing()
    act(moderator, "listing", listing.pk, "suspend", reason="fake")
    deliver()
    deliver()
    sent = Notification.objects.get()
    assert sent.user_id == listing.shop.owner_id
    assert (sent.template, sent.context) == ("listing_suspended", {"reason": "fake"})


def test_each_decision_tells_the_right_person(moderator):
    review, shop, kept = make_review(), make_shop(), make_shop()
    accepted, rejected = make_dispute(), make_dispute()
    act(moderator, "review", review.pk, "hide")
    act(moderator, "review", review.pk, "restore")
    act(moderator, "shop", shop.pk, "suspend")
    act(moderator, "shop", shop.pk, "restore")
    flag("shop", kept.pk)
    act(moderator, "shop", kept.pk, "keep")  # rien n'a changé pour son propriétaire
    decide(moderator, accepted, True)
    decide(moderator, rejected, False)
    deliver()
    author = review.transaction.client_id
    assert list(Notification.objects.order_by("pk").values_list("user_id", "template")) == [
        (author, "review_hidden"),
        (author, "review_restored"),
        (shop.owner_id, "shop_suspended"),
        (shop.owner_id, "shop_restored"),
        (accepted.transaction.client_id, "dispute_accepted"),
        (rejected.transaction.client_id, "dispute_rejected"),
    ]


def test_messages_have_a_text_for_every_reason():
    from apps.core.notifications.templates import TEMPLATES

    for reason in Report.Reason.values:
        for name in ("review_hidden", "listing_suspended", "shop_suspended"):
            body = TEMPLATES[name].body({"reason": reason})
            assert reason not in body.split()
            assert len(body) < 160


def test_the_event_carries_identifiers_only(moderator):
    shop = make_shop()
    act(moderator, "shop", shop.pk, "suspend")
    payload = OutboxEvent.objects.get(event_type=services.ACTION_TAKEN).payload
    assert payload == {
        "version": 1,
        "action_id": ModerationAction.objects.get().pk,
        "author_id": shop.owner_id,
    }
