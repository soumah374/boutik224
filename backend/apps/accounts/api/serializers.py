import uuid

from django.core.validators import RegexValidator
from rest_framework import serializers


class StrictCharField(serializers.CharField):
    """Refuse les non-chaînes (DRF convertit sinon 622123456 en « 622123456 »)."""

    def to_internal_value(self, data: object) -> str:
        if not isinstance(data, str):
            self.fail("invalid")
        return super().to_internal_value(data)


class OtpPhoneSerializer(serializers.Serializer):
    phone = StrictCharField(
        max_length=32,
        help_text=(
            "Numéro mobile guinéen, avec ou sans indicatif (`622 12 34 56`, `+224622123456`). "
            "Normalisé au format E.164."
        ),
    )


class OtpExpirySerializer(serializers.Serializer):
    expires_in = serializers.IntegerField(help_text="Validité du code, en secondes.")


class StrictUUIDField(serializers.UUIDField):
    """Refuse les non-chaînes (DRF accepte sinon un entier comme UUID)."""

    def to_internal_value(self, data: object) -> uuid.UUID:
        if not isinstance(data, str):
            self.fail("invalid", value=data)
        return super().to_internal_value(data)


class OtpVerifySerializer(serializers.Serializer):
    phone = StrictCharField(
        max_length=32, help_text="Numéro auquel le code a été envoyé (tout format accepté)."
    )
    code = StrictCharField(
        trim_whitespace=False,
        max_length=6,
        validators=[RegexValidator(r"\A[0-9]{6}\Z", "Le code comporte exactement 6 chiffres.")],
        help_text="Code à 6 chiffres reçu par SMS.",
    )
    device_id = StrictUUIDField(
        help_text=(
            "Identifiant d'installation de l'appareil : UUID v4 généré une fois par l'application "
            "(ex. `crypto.randomUUID()`) et conservé localement."
        )
    )
    device_name = StrictCharField(
        max_length=100,
        required=False,
        allow_blank=True,
        help_text="Nom d'appareil facultatif, affiché à l'utilisateur (ex. « Tecno Spark »).",
    )


class TokenPairSerializer(serializers.Serializer):
    access = serializers.CharField(help_text="JWT d'accès, à envoyer en `Authorization: Bearer`.")
    refresh = serializers.CharField(help_text="Jeton de rafraîchissement, lié à l'appareil.")
    access_expires_in = serializers.IntegerField(help_text="Durée de l'accès, en secondes.")
    refresh_expires_in = serializers.IntegerField(help_text="Durée du rafraîchissement (secondes).")
    is_new_user = serializers.BooleanField(
        help_text="Vrai si le compte vient d'être créé (premier passage) : onboarding."
    )
