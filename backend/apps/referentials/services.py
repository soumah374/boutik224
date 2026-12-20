"""Charge utile publique (déjà sérialisée) des référentiels, via le cache."""

from typing import Any

from . import cache, selectors
from .api import serializers


def communes_payload() -> dict[str, Any]:
    return cache.get_or_build(
        cache.COMMUNES,
        lambda: serializers.CommuneSerializer(selectors.active_communes(), many=True).data,
    )


def categories_payload() -> dict[str, Any]:
    return cache.get_or_build(
        cache.CATEGORIES,
        lambda: serializers.CategorySerializer(selectors.active_categories(), many=True).data,
    )


def trades_payload() -> dict[str, Any]:
    return cache.get_or_build(
        cache.TRADES,
        lambda: serializers.TradeSerializer(selectors.active_trades(), many=True).data,
    )
