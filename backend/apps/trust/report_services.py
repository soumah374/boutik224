"""Signalements et modération des avis (BE-035).

Un avis signalé reste publié et compté jusqu'à la décision de l'équipe (décision du 2026-12-30).
Suspendre une annonce ou une vitrine reste l'affaire de leur module ; la file et les actions du
back-office sont BE-063, qui appelle ces services.

Ordre des verrous : compte, vitrine, avis, signalements.
"""

import logging
from typing import Any

import redis
from django.conf import settings
from django.contrib.postgres.aggregates import ArrayAgg
from django.db import IntegrityError, transaction
from django.db.models import Count, Min, QuerySet
from django.utils import timezone

from apps.accounts.models import User
from apps.core.exceptions import RateLimitedError
from apps.core.public_text import clean_public_paragraphs
from apps.core.rate_limit import hit
from apps.listings import listing_services
from apps.shops import services as shop_services

from . import review_services
from .errors import (
    AlreadyReportedError,
    ModerationForbiddenError,
    OwnContentError,
    ReportTargetNotFoundError,
    ReviewNotFoundError,
)
from .models import Report, Review

logger = logging.getLogger(__name__)

DETAILS_MAX_LENGTH = 500
DAY_SECONDS = 86_400


def _enforce_quota(reporter: User) -> None:
    """Par compte et par jour, refus compris. Ouvert si Redis est indisponible."""
    try:
        result = hit(
            f"trust:report:quota:user:{reporter.pk}",
            limit=int(settings.REPORT_DAILY_LIMIT),
            window_seconds=DAY_SECONDS,
        )
    except redis.RedisError:
        logger.error("report_quota_unavailable")
        return
    if not result.allowed:
        raise RateLimitedError(retry_after=result.retry_after)


def _reportable_review(review_id: int) -> tuple[int | None, Review]:
    """(auteur, avis verrouillé) d'un avis visible de tous."""
    review = (
        Review.objects.select_for_update(of=("self",))
        .select_related("transaction")
        .filter(pk=review_id, status__in=Review.VISIBLE)
        .first()
    )
    if review is None:
        raise ReportTargetNotFoundError()
    shop = shop_services.shop_ref(review.shop_id)
    if shop is None or not shop.is_public:
        raise ReportTargetNotFoundError()
    return review.transaction.client_id, review


def _owner_of(target: str, target_id: int) -> int:
    """Propriétaire de l'annonce ou de la vitrine, si elle est visible de tous."""
    if target == Report.Target.LISTING:
        rows = listing_services.public_listings().filter(pk=target_id)
        owner_id = rows.values_list("shop__owner_id", flat=True).first()
    else:
        shop = shop_services.shop_ref(target_id)
        owner_id = shop.owner_id if shop is not None and shop.is_public else None
    if owner_id is None:
        raise ReportTargetNotFoundError()
    return owner_id


def report(reporter: User, target: str, target_id: int, reason: str, details: str = "") -> Report:
    """Une fois par personne et par contenu, même après la décision."""
    _enforce_quota(reporter)
    with transaction.atomic():
        review_services.lock_live_account(reporter)
        review = None
        if target == Report.Target.REVIEW:
            owner_id, review = _reportable_review(target_id)
        else:
            owner_id = _owner_of(target, target_id)
        if owner_id == reporter.pk:
            raise OwnContentError()
        try:
            with transaction.atomic():
                created = Report.objects.create(
                    reporter=reporter,
                    target=target,
                    target_id=target_id,
                    reason=reason,
                    details=clean_public_paragraphs(details, DETAILS_MAX_LENGTH),
                )
        except IntegrityError:
            raise AlreadyReportedError() from None
        if review is not None and review.status == Review.Status.PUBLISHED:
            review.transition_to(Review.Status.REPORTED)
    return created


# --------------------------------------------------------------------------------- décisions
def open_reports() -> QuerySet[Report]:
    """File de modération, le plus ancien d'abord."""
    return Report.objects.filter(status=Report.Status.OPEN).order_by("pk")


def reported_contents(target: str | None = None) -> QuerySet[Report, dict[str, Any]]:
    """File regroupée par contenu : une ligne par cible, la plus anciennement signalée d'abord."""
    rows = open_reports().order_by()
    if target is not None:
        rows = rows.filter(target=target)
    return rows.values("target", "target_id").annotate(
        first_report_id=Min("pk"),
        first_reported_at=Min("created_at"),
        report_count=Count("pk"),
        reasons=ArrayAgg("reason", distinct=True, order_by="reason"),
    )


def reports_on(target: str, target_id: int) -> QuerySet[Report]:
    """Signalements d'un contenu, traités compris, le plus récent d'abord."""
    return Report.objects.filter(target=target, target_id=target_id).order_by("-pk")


def _ensure_moderator(actor: User) -> None:
    if not (actor.is_active and actor.is_staff):
        raise ModerationForbiddenError()


def _close(target: str, target_id: int, status: str, moderator: User) -> int:
    return (
        open_reports()
        .filter(target=target, target_id=target_id)
        .update(status=status, decided_at=timezone.now(), decided_by=moderator)
    )


def settle_reports(moderator: User, target: str, target_id: int, *, upheld: bool) -> int:
    """Clôt ensemble les signalements ouverts d'une annonce ou d'une vitrine, une fois la mesure
    prise par leur module ; renvoie leur nombre."""
    _ensure_moderator(moderator)
    if target == Report.Target.REVIEW:
        raise ValueError("Un avis se décide par hide_review ou keep_review.")
    status = Report.Status.UPHELD if upheld else Report.Status.DISMISSED
    return _close(target, target_id, status, moderator)


def dismiss_reports(moderator: User, target: str, target_id: int) -> int:
    """Aucune mesure : signalements rejetés, ou sans objet si le contenu n'est plus en ligne."""
    _ensure_moderator(moderator)
    if target == Report.Target.REVIEW:
        raise ValueError("Un avis se décide par hide_review ou keep_review.")
    try:
        _owner_of(target, target_id)
    except ReportTargetNotFoundError:
        return _close(target, target_id, Report.Status.OBSOLETE, moderator)
    return _close(target, target_id, Report.Status.DISMISSED, moderator)


@transaction.atomic
def _decide(moderator: User, review_id: int, target: str, *, allowed_from: set[str]) -> Review:
    _ensure_moderator(moderator)
    shop_id = Review.objects.filter(pk=review_id).values_list("shop_id", flat=True).first()
    if shop_id is None:
        raise ReviewNotFoundError()
    shop_services.lock_for_rating(shop_id)
    review = Review.objects.select_for_update().get(pk=review_id)
    review.transition_to(target, allowed_from=allowed_from)
    outcome = Report.Status.UPHELD if target == Review.Status.HIDDEN else Report.Status.DISMISSED
    _close(Report.Target.REVIEW, review_id, outcome, moderator)
    review_services.refresh_rating(shop_id)
    return review


def hide_review(moderator: User, review_id: int) -> Review:
    """Masqué : absent de l'affichage public et de la note. Ses signalements sont retenus."""
    return _decide(moderator, review_id, Review.Status.HIDDEN, allowed_from=set(Review.VISIBLE))


def keep_review(moderator: User, review_id: int) -> Review:
    """Signalements rejetés : l'avis reste publié."""
    return _decide(
        moderator, review_id, Review.Status.PUBLISHED, allowed_from={Review.Status.REPORTED}
    )


def restore_review(moderator: User, review_id: int) -> Review:
    """Masqué par erreur : de nouveau publié et compté."""
    return _decide(
        moderator, review_id, Review.Status.PUBLISHED, allowed_from={Review.Status.HIDDEN}
    )


def erase_reporter_texts(user_id: int) -> None:
    """Suppression de compte : explications libres effacées, signalements gardés. Rejouable."""
    Report.objects.filter(reporter_id=user_id).exclude(details="").update(details="")
