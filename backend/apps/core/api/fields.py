"""Champs et mixins de sérialiseurs stricts, communs aux modules."""

import unicodedata
from typing import Any

from rest_framework import serializers


class StrictCharField(serializers.CharField):
    def to_internal_value(self, data: object) -> str:
        if not isinstance(data, str):
            self.fail("invalid")
        return super().to_internal_value(data)


class PlainTextField(StrictCharField):
    """Texte brut : seuls les retours à la ligne et tabulations sont admis comme contrôles."""

    def to_internal_value(self, data: object) -> str:
        value = super().to_internal_value(data)
        if any(unicodedata.category(c) == "Cc" and c not in "\n\r\t" for c in value):
            raise serializers.ValidationError("Caractères non autorisés.")
        return value


class StrictIntegerField(serializers.IntegerField):
    """Entier JSON seulement (ni chaîne, ni booléen, ni décimal)."""

    def to_internal_value(self, data: object) -> int:
        if type(data) is not int:
            self.fail("invalid")
        return super().to_internal_value(data)


class StrictFieldsMixin:
    """Tout champ inconnu (ou non modifiable) est refusé (400)."""

    def to_internal_value(self, data: Any) -> Any:
        if isinstance(data, dict):
            unknown = set(data) - set(self.fields)  # type: ignore[attr-defined]
            if unknown:
                message = "Champ non modifiable ou inconnu."
                # Le nom vient du client : un substitut isolé ferait échouer le rendu de la réponse.
                names = [n.encode(errors="backslashreplace").decode() for n in sorted(unknown)]
                raise serializers.ValidationError({name: [message] for name in names})
        return super().to_internal_value(data)  # type: ignore[misc]
