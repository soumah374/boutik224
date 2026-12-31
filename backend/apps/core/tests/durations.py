"""Saisie d'une durée métier dans les tests des modules (BE-065)."""

from datetime import datetime

from django.db import transaction
from freezegun import freeze_time

from apps.core import parameters


def enter(key: str, days: int, at: datetime | None = None) -> None:
    """`at` : date de la saisie ; sinon maintenant."""
    if at is not None:
        with freeze_time(at):
            enter(key, days)
        return
    with transaction.atomic():
        parameters.set_days(key, days)
