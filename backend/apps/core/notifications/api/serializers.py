import re

from rest_framework import serializers

_TOKEN = re.compile(r"[!-~]{1,4096}")  # ASCII imprimable, sans espace


class PushTokenSerializer(serializers.Serializer):
    token = serializers.CharField(
        max_length=4096,
        trim_whitespace=False,
        help_text="Jeton FCM de l'application ou du navigateur.",
    )

    def validate_token(self, value: str) -> str:
        # Le message ne reprend jamais la valeur reçue.
        if not isinstance(self.initial_data.get("token"), str) or not _TOKEN.fullmatch(value):
            raise serializers.ValidationError("Jeton invalide.")
        return value
