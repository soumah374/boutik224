"""Validation des saisies de la vitrine (bornes géographiques, horaires, clés de photo)."""

from __future__ import annotations

import re
from typing import Any

# Boîte englobante approximative de la Guinée (marge incluse) : refuse les coordonnées
# fantaisistes ou inversées (lat/lng permutés).
LAT_RANGE = (7.0, 12.8)
LNG_RANGE = (-15.2, -7.5)

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
MAX_INTERVALS_PER_DAY = 3
_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
PHOTO_KEY = re.compile(
    r"^shops/(?P<shop_id>\d+)/[A-Za-z0-9][A-Za-z0-9._-]{0,99}\.(jpg|jpeg|png|webp)$"
)


def validate_location(value: Any) -> tuple[float, float]:
    """`{"lat": .., "lng": ..}` dans la boîte de la Guinée ; retourne `(lat, lng)`."""
    if not isinstance(value, dict) or set(value) != {"lat", "lng"}:
        raise ValueError('Attendu : {"lat": nombre, "lng": nombre}.')
    lat, lng = value["lat"], value["lng"]
    for number in (lat, lng):
        if isinstance(number, bool) or not isinstance(number, int | float):
            raise ValueError("Latitude et longitude doivent être des nombres.")
    if not (LAT_RANGE[0] <= lat <= LAT_RANGE[1] and LNG_RANGE[0] <= lng <= LNG_RANGE[1]):
        raise ValueError("Position hors de la Guinée.")
    return float(lat), float(lng)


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
