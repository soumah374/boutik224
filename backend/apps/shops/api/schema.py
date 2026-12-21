"""Schéma OpenAPI des champs JSON personnalisés de la vitrine."""

from typing import Any

from drf_spectacular.extensions import OpenApiSerializerFieldExtension
from drf_spectacular.openapi import AutoSchema


class LocationFieldExtension(OpenApiSerializerFieldExtension):
    target_class = "apps.shops.api.serializers.LocationField"

    def map_serializer_field(self, auto_schema: AutoSchema, direction: str) -> dict[str, Any]:
        return {
            "type": "object",
            "required": ["lat", "lng"],
            "properties": {
                "lat": {"type": "number", "minimum": 7.0, "maximum": 12.8},
                "lng": {"type": "number", "minimum": -15.2, "maximum": -7.5},
            },
            "additionalProperties": False,
        }


class OpeningHoursFieldExtension(OpenApiSerializerFieldExtension):
    target_class = "apps.shops.api.serializers.OpeningHoursField"

    def map_serializer_field(self, auto_schema: AutoSchema, direction: str) -> dict[str, Any]:
        interval = {
            "type": "array",
            "items": {"type": "string", "pattern": "^([01]\\d|2[0-3]):[0-5]\\d$"},
            "minItems": 2,
            "maxItems": 2,
        }
        day = {"type": "array", "items": interval, "maxItems": 3}
        return {
            "type": "object",
            "properties": dict.fromkeys(("mon", "tue", "wed", "thu", "fri", "sat", "sun"), day),
            "additionalProperties": False,
        }
