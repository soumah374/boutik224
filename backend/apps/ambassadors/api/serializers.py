"""Sérialiseurs des ambassadeurs : écriture stricte, lecture réduite au nécessaire."""

from rest_framework import serializers

from apps.core.api.fields import StrictCharField, StrictFieldsMixin


class ReferralWriteSerializer(StrictFieldsMixin, serializers.Serializer):
    code = StrictCharField(
        max_length=20, help_text="Code de l'ambassadeur (6 caractères ; casse et tirets ignorés)."
    )


class ReferralSerializer(serializers.Serializer):
    code = serializers.CharField(source="ambassador.code")
    attached_at = serializers.DateTimeField()
