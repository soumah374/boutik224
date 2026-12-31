"""Périodes des statistiques : des jours entiers de Conakry, qui est à l'heure UTC."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from django.utils import timezone

DEFAULT_DAYS = 30
MAX_DAYS = 90


@dataclass(frozen=True)
class Period:
    first_day: date
    last_day: date

    @classmethod
    def last(cls, days: int) -> Period:
        """Les `days` derniers jours, aujourd'hui compris."""
        today = timezone.now().date()
        return cls(today - timedelta(days=days - 1), today)

    def previous(self) -> Period:
        """La période de même longueur qui précède."""
        length = self.last_day - self.first_day + timedelta(days=1)
        return Period(self.first_day - length, self.last_day - length)

    @property
    def start(self) -> datetime:
        """Premier instant compris."""
        return datetime.combine(self.first_day, time.min, tzinfo=UTC)

    @property
    def end(self) -> datetime:
        """Premier instant exclu."""
        return datetime.combine(self.last_day + timedelta(days=1), time.min, tzinfo=UTC)
