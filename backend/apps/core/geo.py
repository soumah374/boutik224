"""Position géographique saisie (WGS84), commune aux modules."""

from typing import Any

# Boîte englobante approximative de la Guinée (marge incluse) : refuse les coordonnées
# fantaisistes ou inversées (lat/lng permutés).
LAT_RANGE = (7.0, 12.8)
LNG_RANGE = (-15.2, -7.5)

LOCATION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["lat", "lng"],
    "properties": {
        "lat": {"type": "number", "minimum": LAT_RANGE[0], "maximum": LAT_RANGE[1]},
        "lng": {"type": "number", "minimum": LNG_RANGE[0], "maximum": LNG_RANGE[1]},
    },
    "additionalProperties": False,
}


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
