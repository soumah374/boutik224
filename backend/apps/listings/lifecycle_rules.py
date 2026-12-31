"""Durées du cycle de vie (BE-025, réglables en base depuis BE-065). Seul point de lecture."""

from dataclasses import dataclass

from apps.core import parameters


@dataclass(frozen=True)
class LifecycleRules:
    expire_after: parameters.Schedule  # sans mise à jour du propriétaire, selon sa date
    archive_after: parameters.Schedule  # après l'expiration, selon sa date


def lifecycle_rules() -> LifecycleRules:
    expiry, archiving = parameters.schedules(
        parameters.LISTING_EXPIRY, parameters.LISTING_ARCHIVE
    )
    return LifecycleRules(expire_after=expiry, archive_after=archiving)
