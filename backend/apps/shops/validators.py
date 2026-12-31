"""Validation des saisies de la vitrine (bornes géographiques, horaires, clés de photo)."""

from __future__ import annotations

import re
from typing import Any

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
MAX_INTERVALS_PER_DAY = 3
_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
PHOTO_KEY = re.compile(
    r"^shops/(?P<shop_id>\d+)/[A-Za-z0-9][A-Za-z0-9._-]{0,99}\.(jpg|jpeg|png|webp)$"
)


def validate_opening_hours(value: Any) -> dict[str, list[list[str]]]:
    """`{"mon": [["08:00", "18:00"]], ...}` : jours connus, plages ordonnées sans chevauchement."""
    if not isinstance(value, dict):
        raise ValueError("Attendu : un objet jour -> plages horaires.")
    clean: dict[str, list[list[str]]] = {}
    for day, intervals in value.items():
        if day not in DAYS:
            raise ValueError(f"Jour inconnu : {day!r} (attendu : {', '.join(DAYS)}).")
        if not isinstance(intervals, list) or len(intervals) > MAX_INTERVALS_PER_DAY:
            raise ValueError(f"{day} : au plus {MAX_INTERVALS_PER_DAY} plages.")
        parsed: list[list[str]] = []
        for interval in intervals:
            valid = (
                isinstance(interval, list)
                and len(interval) == 2
                and all(isinstance(t, str) and _TIME.match(t) for t in interval)
            )
            if not valid or interval[0] >= interval[1]:
                raise ValueError(f"{day} : plage invalide (format HH:MM, début < fin).")
            if parsed and interval[0] < parsed[-1][1]:
                raise ValueError(f"{day} : plages chevauchantes ou non ordonnées.")
            parsed.append([interval[0], interval[1]])
        clean[day] = parsed
    return clean
