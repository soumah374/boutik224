"""Avis vérifiés (BE-034) : un avis au plus par prestation confirmée, publié tout de suite.

Ordre des verrous : compte, prestation, vitrine, avis. Celui de la vitrine sérialise tout ce qui
change sa note : deux avis simultanés comptent tous les deux.
"""

from collections.abc import Sequence

from django.db import transaction
from django.db.models import Avg, Count, Q
from django.utils import timezone

from apps.accounts.models import User
from apps.core import parameters
from apps.core.public_text import clean_public_paragraphs
from apps.shops import services as shop_services

from .errors import (
    AccountUnavailableError,
    DisputeOpenError,
    NoConfirmedTransactionError,
    NotShopOwnerError,
    ReviewExistsError,
    ReviewNotFoundError,
    ReviewWindowClosedError,
    ShopUnavailableError,
)
from .models import Dispute, Report, Review, Transaction

TEXT_MAX_LENGTH = 1000


def clean_text(text: str) -> str:
    return clean_public_paragraphs(text, TEXT_MAX_LENGTH)


def lock_live_account(user: User) -> None:
    """Attend une suppression de compte en cours : rien n'est écrit après elle."""
    live = User.objects.select_for_update().filter(
        pk=user.pk, is_active=True, anonymized_at__isnull=True
    )
    if live.first() is None:
        raise AccountUnavailableError()


def review_windows() -> parameters.Schedule:
    """Délais d'avis successifs ; celui d'un passage est en vigueur à sa confirmation."""
    return parameters.schedule(parameters.REVIEW_WINDOW)


def is_reviewable(subject: Transaction, windows: parameters.Schedule | None = None) -> bool:
    """Le client peut encore donner son avis (`review` et `dispute` chargés par l'appelant ;
    `windows` : `review_windows()`, à charger une fois pour une liste). Pas pendant une
    contestation (décision du 2026-12-30)."""
    windows = windows or review_windows()
    return (
        subject.status == Transaction.Status.CONFIRMED
        and subject.confirmed_at is not None
        and timezone.now() <= subject.confirmed_at + windows.at(subject.confirmed_at)
        and getattr(subject, "review", None) is None
        and getattr(getattr(subject, "dispute", None), "status", None) != Dispute.Status.OPEN
    )


@transaction.atomic
def create_review(client: User, transaction_id: int, rating: int, text: str = "") -> Review:
    lock_live_account(client)
    subject = (
        Transaction.objects.select_for_update()
        .filter(pk=transaction_id, client_id=client.pk, status=Transaction.Status.CONFIRMED)
        .first()
    )
    if subject is None or subject.confirmed_at is None:
        raise NoConfirmedTransactionError()
    if Review.objects.filter(transaction=subject).exists():
        raise ReviewExistsError()
    if Dispute.objects.filter(transaction=subject, status=Dispute.Status.OPEN).exists():
        raise DisputeOpenError()
    window = review_windows().at(subject.confirmed_at)
    if timezone.now() > subject.confirmed_at + window:
        raise ReviewWindowClosedError(window.days)
    if not shop_services.lock_for_rating(subject.shop_id).is_public:
        raise ShopUnavailableError()
    review = Review.objects.create(
        transaction=subject, shop_id=subject.shop_id, rating=rating, text=clean_text(text)
    )
    refresh_rating(subject.shop_id)
    return review


def withdraw_review(subject: Transaction) -> None:
    """Prestation annulée après contestation : son avis n'est plus affiché ni compté.
    À appeler dans la transaction qui annule, prestation verrouillée."""
    shop_services.lock_for_rating(subject.shop_id)
    review = Review.objects.select_for_update().filter(transaction=subject).first()
    if review is None:
        return
    review.transition_to(Review.Status.WITHDRAWN)
    Report.objects.filter(
        target=Report.Target.REVIEW, target_id=review.pk, status=Report.Status.OPEN
    ).update(status=Report.Status.OBSOLETE, decided_at=timezone.now())
    refresh_rating(subject.shop_id)


def moderated_reviews(review_ids: Sequence[int]) -> list[Review]:
    """Avis tels que la modération les voit, dans tous leurs états."""
    return list(Review.objects.filter(pk__in=review_ids).select_related("transaction"))


def refresh_rating(shop_id: int) -> None:
    """Recalcul complet sur les avis affichés, vitrine verrouillée par l'appelant."""
    found = Review.objects.filter(shop_id=shop_id, status__in=Review.VISIBLE).aggregate(
        average=Avg("rating"), count=Count("pk")
    )
    shop_services.set_rating(shop_id, average=found["average"], count=found["count"])


@transaction.atomic
def reply_to_review(actor: User, shop_id: int, review_id: int, text: str) -> Review:
    """Réponse publique, unique : une nouvelle remplace la précédente."""
    lock_live_account(actor)
    shop = shop_services.shop_ref(shop_id)
    if shop is None or (shop.owner_id != actor.pk and not shop.is_public):
        raise ReviewNotFoundError()
    if shop.owner_id != actor.pk:
        raise NotShopOwnerError()
    review = (
        Review.objects.select_for_update()
        .filter(pk=review_id, shop_id=shop_id, status__in=Review.VISIBLE)
        .first()
    )
    if review is None:
        raise ReviewNotFoundError()
    review.reply = clean_text(text)
    review.replied_at = timezone.now()
    review.save(update_fields=["reply", "replied_at"])
    return review


def erase_account_texts(user_id: int) -> None:
    """Suppression de compte : textes et réponses des avis écrits par ce compte ou reçus par sa
    vitrine. La note, qui ne désigne personne, reste. Rejouable."""
    # Avis vides compris : une réponse en cours d'écriture est ainsi attendue, puis effacée.
    concerned = Review.objects.filter(Q(transaction__client_id=user_id) | Q(shop__owner_id=user_id))
    concerned.update(text="", reply="", replied_at=None)
