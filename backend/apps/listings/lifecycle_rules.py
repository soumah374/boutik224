"""Durées du cycle de vie (BE-025). Seul point de lecture : un réglage en base (BE-065)
remplacera le corps de `lifecycle_rules`, sans toucher à ses appelants."""

from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings


@dataclass(frozen=True)
class LifecycleRules:
    expire_after: timedelta  # sans mise à jour du propriétaire
    archive_after: timedelta  # après l'expiration


def lifecycle_rules() -> LifecycleRules:
    return LifecycleRules(
        expire_after=timedelta(days=int(settings.LISTING_EXPIRY_DAYS)),
        archive_after=timedelta(days=int(settings.LISTING_ARCHIVE_AFTER_DAYS)),
    )
