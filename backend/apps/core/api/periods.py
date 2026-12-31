"""Paramètre `days` des statistiques."""

from rest_framework import serializers

from ..periods import DEFAULT_DAYS, MAX_DAYS


class PeriodQuerySerializer(serializers.Serializer):
    days = serializers.IntegerField(min_value=1, max_value=MAX_DAYS, default=DEFAULT_DAYS)
