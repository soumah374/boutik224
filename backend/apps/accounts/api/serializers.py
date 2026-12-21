from rest_framework import serializers


class StrictCharField(serializers.CharField):
    """Refuse les non-chaînes (DRF convertit sinon 622123456 en « 622123456 »)."""

    def to_internal_value(self, data: object) -> str:
        if not isinstance(data, str):
            self.fail("invalid")
        return super().to_internal_value(data)


class OtpRequestSerializer(serializers.Serializer):
    phone = StrictCharField(
        max_length=32,
        help_text=(
            "Numéro mobile guinéen, avec ou sans indicatif (`622 12 34 56`, `+224622123456`). "
            "Normalisé au format E.164."
        ),
    )


class OtpRequestAcceptedSerializer(serializers.Serializer):
    expires_in = serializers.IntegerField(help_text="Validité du code, en secondes.")
