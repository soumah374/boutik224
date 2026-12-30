"""Lectures de la modération : file, contenus, trace."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field

from django.db.models import QuerySet

from apps.listings import listing_services
from apps.listings.services import PublicImage
from apps.shops import services as shop_services
from apps.trust import review_services

from .models import ModerationAction

Target = ModerationAction.Target


@dataclass(frozen=True)
class Content:
    """Un contenu publié au moins une fois et toujours présent, tel que l'équipe le juge."""

    author_id: int | None  # jamais affiché
    shop_id: int
    status: str
    title: str = ""
    text: str = ""
    reply: str = ""
    rating: int | None = None
    images: dict[str, PublicImage] = field(default_factory=dict)


def contents(keys: Iterable[tuple[str, int]]) -> dict[tuple[str, int], Content]:
    """Contenus encore présents, en un nombre de requêtes indépendant de leur nombre."""
    ids: dict[str, list[int]] = defaultdict(list)
    for target, target_id in keys:
        ids[target].append(target_id)
    found: dict[tuple[str, int], Content] = {}
    for review in review_services.moderated_reviews(ids[Target.REVIEW]):
        found[Target.REVIEW, review.pk] = Content(
            author_id=review.transaction.client_id,
            shop_id=review.shop_id,
            status=review.status,
            text=review.text,
            reply=review.reply,
            rating=review.rating,
        )
    for listing in listing_services.moderated_listings(ids[Target.LISTING]):
        found[Target.LISTING, listing.id] = Content(
            author_id=listing.owner_id,
            shop_id=listing.shop_id,
            status=listing.status,
            title=listing.title,
            text=listing.description,
            images=listing.images,
        )
    for shop in shop_services.moderated_shops(ids[Target.SHOP]):
        found[Target.SHOP, shop.pk] = Content(
            author_id=shop.owner_id,
            shop_id=shop.pk,
            status=shop.status,
            title=shop.name,
            text=shop.description,
        )
    return found


def actions(target: str | None = None, target_id: int | None = None) -> QuerySet[ModerationAction]:
    rows = ModerationAction.objects.all()
    if target is not None:
        rows = rows.filter(target=target)
    if target_id is not None:
        rows = rows.filter(target_id=target_id)
    return rows
