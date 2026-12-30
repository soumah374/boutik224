"""Modèles de messages : français, courts, lisibles sur un écran verrouillé.

Ni nom, ni numéro, ni montant : le détail se lit dans l'application. Un SMS coûte : un modèle
ne l'autorise que s'il le dit (`sms_allowed`). Les textes SMS restent dans l'alphabet GSM-7
(é, è, à, ù passent ; ê, â, ô, î et le ç minuscule non).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

SERVICE = "service"  # toujours permis
MARKETING = "marketing"  # seulement avec le consentement, lu au moment de l'envoi

_GSM7 = frozenset(
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?"
    "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà"
)


@dataclass(frozen=True)
class Template:
    name: str
    category: str
    title: str
    body: Callable[[Mapping[str, Any]], str]
    params: frozenset[str] = frozenset()
    sms_allowed: bool = False


def is_gsm7(text: str) -> bool:
    return set(text) <= _GSM7


def sms_text(body: str) -> str:
    return f"Boutik224 : {body}"


def _listings(context: Mapping[str, Any], one: str, many: str) -> str:
    count = int(context["count"])
    return f"{count} de vos annonces {one if count == 1 else many}"


TEMPLATES: dict[str, Template] = {
    template.name: template
    for template in (
        Template(
            name="listing_expired",
            category=SERVICE,
            title="Annonces expirées",
            params=frozenset({"count"}),
            body=lambda c: (
                _listings(c, "a expiré.", "ont expiré.")
                + " Ouvrez Boutik224 pour les remettre en ligne."
            ),
        ),
        Template(
            name="listing_archived",
            category=SERVICE,
            title="Annonces archivées",
            params=frozenset({"count"}),
            body=lambda c: _listings(c, "a été archivée.", "ont été archivées."),
        ),
        Template(
            name="reward_unlocked",
            category=SERVICE,
            title="Récompense gagnée",
            body=lambda c: "Une récompense vous attend en boutique, valable 60 jours.",
        ),
        Template(
            name="reward_used",
            category=SERVICE,
            title="Récompense utilisée",
            body=lambda c: "Votre récompense de fidélité vient d'être utilisée en boutique.",
        ),
    )
}
