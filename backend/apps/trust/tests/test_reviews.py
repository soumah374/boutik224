"""BE-034 : avis liés à une prestation confirmée, réponse du professionnel, note moyenne."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone
from freezegun import freeze_time

from apps.accounts.models import User
from apps.accounts.services import anonymize_account
from apps.shops import services as shop_services
from apps.shops.models import Shop
from apps.trust import services
from apps.trust.models import Review, Transaction

from .factories import ConfirmedTransactionFactory, TransactionFactory
from .helpers import client_for, make_client, make_shop

pytestmark = pytest.mark.django_db

URL = "/api/v1/reviews/"


@pytest.fixture
def visit():
    return ConfirmedTransactionFactory()


def post(user, visit_id, rating=5, **fields):
    body = {"transaction_id": visit_id, "rating": rating, **fields}
    return client_for(user).post(URL, body, format="json")


def shop_url(shop, review_id=None) -> str:
    base = f"/api/v1/shops/{shop.pk}/reviews/"
    return base if review_id is None else f"{base}{review_id}/reply/"


def reply(user, shop, review_id, text="Merci de votre visite."):
    return client_for(user).put(shop_url(shop, review_id), {"text": text}, format="json")


def rating_of(shop) -> tuple[Decimal | None, int]:
    row = Shop.objects.get(pk=shop.pk)
    return row.rating_average, row.rating_count


def refusal(response) -> tuple[int, str]:
    return response.status_code, response.json()["code"]


# --------------------------------------------------------------------------------- création
def test_a_confirmed_visit_gives_right_to_one_published_review(visit):
    response = post(visit.client, visit.pk, 4, text="  Très bon travail.  ")

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"id", "rating", "text", "created_at", "reply", "replied_at"}
    assert (body["rating"], body["text"], body["reply"]) == (4, "Très bon travail.", "")
    listed = client_for(None).get(shop_url(visit.shop)).json()["results"]
    assert listed == [body]


def test_the_text_is_optional(visit):
    assert post(visit.client, visit.pk).status_code == 201


def test_without_a_confirmed_visit_the_review_is_refused(visit):
    """Même réponse dans tous les cas : rien n'est appris de la prestation d'autrui."""
    pending = TransactionFactory()
    cancelled = ConfirmedTransactionFactory()
    cancelled.transition_to(Transaction.Status.CANCELLED)

    refused = [
        post(make_client(), visit.pk),
        post(visit.shop.owner, visit.pk),
        post(visit.client, 999_999),
        post(pending.client, pending.pk),
        post(cancelled.client, cancelled.pk),
    ]

    assert [refusal(item) for item in refused] == [(403, "no_confirmed_transaction")] * 5
    assert not Review.objects.exists()


def test_an_anonymous_visitor_cannot_write(visit):
    assert post(None, visit.pk).status_code == 401


def test_a_second_review_of_the_same_visit_is_refused(visit):
    post(visit.client, visit.pk, 5)
    assert refusal(post(visit.client, visit.pk, 1)) == (409, "review_exists")
    assert rating_of(visit.shop) == (Decimal("5.00"), 1)


@pytest.mark.parametrize("rating", [0, 6, -1, "4.5", "abc", None, True])
def test_a_rating_out_of_range_is_refused(visit, rating):
    assert refusal(post(visit.client, visit.pk, rating)) == (400, "validation_error")


def test_the_database_refuses_a_rating_out_of_range(visit):
    with pytest.raises(IntegrityError), transaction.atomic():
        Review.objects.create(transaction=visit, shop=visit.shop, rating=6)


def test_a_review_is_possible_for_thirty_days(visit):
    late = ConfirmedTransactionFactory()
    with freeze_time(visit.confirmed_at + timedelta(days=30)):
        assert post(visit.client, visit.pk).status_code == 201
    with freeze_time(late.confirmed_at + timedelta(days=30, seconds=1)):
        assert refusal(post(late.client, late.pk)) == (409, "review_window_closed")


def test_a_hidden_shop_receives_no_review(visit):
    Shop.objects.filter(pk=visit.shop_id).update(status="suspended")
    assert refusal(post(visit.client, visit.pk)) == (409, "shop_unavailable")


def test_a_disabled_account_cannot_write(visit):
    User.objects.filter(pk=visit.client_id).update(is_active=False)
    assert refusal(post(visit.client, visit.pk)) == (403, "account_unavailable")


def test_the_text_is_cleaned_and_phone_numbers_are_masked(visit):
    text = post(visit.client, visit.pk, text="Appelez\u202e le 622 12 34 56").json()["text"]
    assert "622" not in text and "\u202e" not in text


def test_a_text_too_long_is_refused(visit):
    assert refusal(post(visit.client, visit.pk, text="a" * 1001)) == (400, "validation_error")


# ----------------------------------------------------------------------------- note moyenne
def test_the_average_follows_the_reviews():
    shop, other = make_shop(), make_shop()
    assert rating_of(shop) == (None, 0)
    for rating in (5, 4, 4):
        visit = ConfirmedTransactionFactory(shop=shop)
        post(visit.client, visit.pk, rating)

    assert rating_of(shop) == (Decimal("4.33"), 3)
    assert rating_of(other) == (None, 0)
    page = client_for(None).get(f"/api/v1/shops/{shop.pk}/").json()
    assert (page["rating_average"], page["rating_count"]) == (4.33, 3)


def test_an_accepted_dispute_withdraws_the_review(visit):
    other = ConfirmedTransactionFactory(shop=visit.shop)
    post(visit.client, visit.pk, 1)
    post(other.client, other.pk, 5)
    dispute = services.open_dispute(visit.client, visit.pk, "Je n'y étais pas")
    moderator = make_client()
    moderator.is_staff = True
    moderator.save()

    services.decide_dispute(dispute.pk, accepted=True, moderator=moderator)

    assert rating_of(visit.shop) == (Decimal("5.00"), 1)
    listed = client_for(None).get(shop_url(visit.shop)).json()["results"]
    assert [item["rating"] for item in listed] == [5]


def test_a_rejected_dispute_keeps_the_review(visit):
    post(visit.client, visit.pk, 2)
    dispute = services.open_dispute(visit.client, visit.pk, "Erreur")
    moderator = make_client()
    moderator.is_staff = True
    moderator.save()
    services.decide_dispute(dispute.pk, accepted=False, moderator=moderator)
    assert rating_of(visit.shop) == (Decimal("2.00"), 1)


# ---------------------------------------------------------------------------------- lecture
def test_reviews_are_listed_from_the_most_recent_without_their_author():
    shop = make_shop()
    visits = [ConfirmedTransactionFactory(shop=shop) for _ in range(3)]
    for rating, visit in enumerate(visits, start=1):
        post(visit.client, visit.pk, rating)

    response = client_for(None).get(shop_url(shop), {"limit": 2})

    assert [item["rating"] for item in response.json()["results"]] == [3, 2]
    assert response.json()["next"]
    assert all(visit.client.phone not in response.content.decode() for visit in visits)


@pytest.mark.parametrize("status", ["suspended", "closed"])
def test_the_reviews_of_a_hidden_shop_are_hidden(visit, status):
    post(visit.client, visit.pk)
    Shop.objects.filter(pk=visit.shop_id).update(status=status)
    assert client_for(None).get(shop_url(visit.shop)).status_code == 404
    assert client_for(visit.shop.owner).get(shop_url(visit.shop)).status_code == 200


def test_the_client_knows_which_visits_can_be_reviewed(visit):
    def reviewable():
        page = client_for(visit.client).get("/api/v1/transactions/").json()
        return [item["reviewable"] for item in page["results"]]

    assert reviewable() == [True]
    with freeze_time(timezone.now() + timedelta(days=31)):
        assert reviewable() == [False]
    post(visit.client, visit.pk)
    assert reviewable() == [False]


# ------------------------------------------------------------------- réponse du professionnel
def test_the_owner_replies_and_can_correct_the_reply(visit):
    review_id = post(visit.client, visit.pk).json()["id"]

    first = reply(visit.shop.owner, visit.shop, review_id, "Merci !")
    second = reply(visit.shop.owner, visit.shop, review_id, "Merci, à bientôt. 622123456")

    assert (first.status_code, first.json()["reply"]) == (200, "Merci !")
    assert second.json()["reply"].startswith("Merci, à bientôt.")
    assert "622123456" not in second.json()["reply"]
    listed = client_for(None).get(shop_url(visit.shop)).json()["results"][0]
    assert listed["reply"] == second.json()["reply"] and listed["replied_at"]


def test_only_the_owner_of_the_shop_replies(visit):
    review_id = post(visit.client, visit.pk).json()["id"]
    other = make_shop()

    assert reply(None, visit.shop, review_id).status_code == 401
    assert refusal(reply(visit.client, visit.shop, review_id)) == (403, "not_owner")
    assert refusal(reply(other.owner, other, review_id)) == (404, "not_found")
    assert Review.objects.get().reply == ""


@pytest.mark.parametrize("text", ["", "   ", "\u200b", "a" * 1001])
def test_an_invalid_reply_is_refused(visit, text):
    review_id = post(visit.client, visit.pk).json()["id"]
    assert refusal(reply(visit.shop.owner, visit.shop, review_id, text)) == (
        400,
        "validation_error",
    )


# --------------------------------------------------------------------- suppression de compte
def test_deleting_the_author_erases_the_texts_but_keeps_the_rating(visit):
    review_id = post(visit.client, visit.pk, 3, text="Chez moi, à Kipé").json()["id"]
    reply(visit.shop.owner, visit.shop, review_id, "Merci Aïssatou")

    anonymize_account(visit.client)

    review = Review.objects.get()
    assert (review.text, review.reply, review.rating) == ("", "", 3)
    assert rating_of(visit.shop) == (Decimal("3.00"), 1)


def test_deleting_the_owner_erases_what_is_written_about_the_shop(visit):
    review_id = post(visit.client, visit.pk, 3, text="Demandez Mariama").json()["id"]
    reply(visit.shop.owner, visit.shop, review_id)

    anonymize_account(visit.shop.owner)

    review = Review.objects.get()
    assert (review.text, review.reply) == ("", "")
    assert rating_of(visit.shop) == (None, 0)


# ------------------------------------------------------------ gardes relevées par la QA
def test_a_withdrawn_review_cannot_be_answered(visit):
    review_id = post(visit.client, visit.pk).json()["id"]
    Review.objects.filter(pk=review_id).update(status=Review.Status.WITHDRAWN)
    assert refusal(reply(visit.shop.owner, visit.shop, review_id)) == (404, "not_found")


def test_a_stranger_learns_nothing_of_a_hidden_shop(visit):
    review_id = post(visit.client, visit.pk).json()["id"]
    assert reply(make_client(), visit.shop, review_id).status_code == 403
    Shop.objects.filter(pk=visit.shop_id).update(status="suspended")
    assert refusal(reply(make_client(), visit.shop, review_id)) == (404, "not_found")


def test_a_closed_shop_gets_no_rating_back(visit):
    post(visit.client, visit.pk)
    anonymize_account(visit.shop.owner)
    before = rating_of(visit.shop)
    shop_services.set_rating(visit.shop_id, average=5.0, count=9)
    assert rating_of(visit.shop) == before


def test_no_review_while_a_dispute_is_open():
    """Décision du 2026-12-30 : un passage contesté ne se note pas avant la décision."""
    from apps.accounts.tests.factories import UserFactory
    from apps.trust import review_services, services
    from apps.trust.errors import DisputeOpenError

    visit = ConfirmedTransactionFactory()
    dispute = services.open_dispute(visit.client, visit.pk, "")
    visit.refresh_from_db()
    assert review_services.is_reviewable(visit) is False
    with pytest.raises(DisputeOpenError):
        review_services.create_review(visit.client, visit.pk, 1)

    services.decide_dispute(
        dispute.pk, accepted=False, moderator=UserFactory(role="moderator", is_staff=True)
    )
    visit = type(visit).objects.get(pk=visit.pk)
    assert review_services.is_reviewable(visit) is True
    assert review_services.create_review(visit.client, visit.pk, 1).rating == 1
