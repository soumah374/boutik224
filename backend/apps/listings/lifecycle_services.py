"""Expiration et archivage automatiques (BE-025, États 4.7)."""

from __future__ import annotations

from django.db.models import QuerySet
from django.utils import timezone

from . import listing_selectors as selectors
from .lifecycle_rules import lifecycle_rules
from .models import Actor, Listing


def _move(due: QuerySet[Listing], target: str) -> None:
    for listing in due.order_by("pk"):
        listing.transition_to(target, Actor.SYSTEM)


def apply_lifecycle() -> None:
    rules = lifecycle_rules()
    now = timezone.now()
    _move(selectors.due_to_expire(now - rules.expire_after), Listing.Status.EXPIRED)
    _move(selectors.due_to_archive(now - rules.archive_after), Listing.Status.ARCHIVED)
