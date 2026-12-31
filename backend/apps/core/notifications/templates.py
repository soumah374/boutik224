"""Modèles de messages : français, courts, lisibles sur un écran verrouillé.

Ni nom de personne, ni numéro, ni montant : le détail se lit dans l'application. Un SMS coûte : un
modèle ne l'autorise que s'il le dit (`sms_allowed`). Les textes SMS restent dans l'alphabet GSM-7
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
    # Soumis au quota de `sms_quota` : un SMS par client et par jour.
    sms_daily: bool = False


def is_gsm7(text: str) -> bool:
    return set(text) <= _GSM7


def sms_text(body: str) -> str:
    return f"Boutik224 : {body}"


def _listings(context: Mapping[str, Any], one: str, many: str) -> str:
    count = int(context["count"])
    return f"{count} de vos annonces {one if count == 1 else many}"


def _balance(context: Mapping[str, Any]) -> str:
    count, unit = int(context["balance"]), context["unit"]
    text = f'Votre fidélité chez "{context["shop"]}" : {count} {unit}{"s" if count > 1 else ""}'
    goal = int(context["goal"])
    text += f" sur {goal}." if count <= goal else f" (objectif : {goal})."
    if context["reward"]:
        text += f" Récompense à prendre avant le {context['reward']}."
    return text


def _reward_unlocked(context: Mapping[str, Any]) -> str:
    text = "Une récompense vous attend en boutique"
    # Sans `days` : message mis en file avant BE-065.
    return f"{text}, valable {context['days']} jours." if "days" in context else f"{text}."


# Motifs de modération (`backoffice.ModerationAction.Reason`), tels que l'auteur les lit.
_REASONS = {
    "spam": "publicité ou contenu répété",
    "fake": "contenu faux ou trompeur",
    "offensive": "contenu injurieux ou choquant",
    "illegal": "contenu interdit par la loi",
    "privacy": "donnée personnelle publiée",
}


def _because(text: str) -> Callable[[Mapping[str, Any]], str]:
    return lambda c: f"{text} Motif : {_REASONS.get(c['reason'], 'non-respect des règles')}."


def _fixed(name: str, title: str, text: str) -> Template:
    return Template(name=name, category=SERVICE, title=title, body=lambda c: text)


def _removal(name: str, title: str, text: str) -> Template:
    return Template(
        name=name, category=SERVICE, title=title, body=_because(text), params=frozenset({"reason"})
    )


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
            name="loyalty_balance",
            category=SERVICE,
            title="Votre fidélité",
            params=frozenset({"shop", "balance", "goal", "unit", "reward"}),
            body=_balance,
            sms_allowed=True,
            sms_daily=True,
        ),
        Template(
            name="reward_unlocked",
            category=SERVICE,
            title="Récompense gagnée",
            params=frozenset({"days"}),
            body=_reward_unlocked,
        ),
        _fixed(
            "reward_used",
            "Récompense utilisée",
            "Votre récompense de fidélité vient d'être utilisée en boutique.",
        ),
        _fixed(
            "boost_started",
            "Boost démarré",
            "Votre annonce est mise en avant. La date de fin est dans l'application.",
        ),
        _fixed(
            "boost_refund_due",
            "Boost non démarré",
            "Votre boost payé n'a pas pu démarrer. Notre équipe va vous rembourser.",
        ),
        _removal("review_hidden", "Avis masqué", "Votre avis n'est plus affiché."),
        _fixed("review_restored", "Avis rétabli", "Votre avis est de nouveau affiché."),
        _removal("listing_suspended", "Annonce suspendue", "Une de vos annonces est suspendue."),
        _fixed("listing_restored", "Annonce rétablie", "Votre annonce est de nouveau en ligne."),
        _removal("shop_suspended", "Vitrine suspendue", "Votre vitrine est suspendue."),
        _fixed("shop_restored", "Vitrine rétablie", "Votre vitrine est de nouveau en ligne."),
        _fixed(
            "dispute_accepted",
            "Contestation acceptée",
            "Votre contestation est acceptée : le passage est annulé.",
        ),
        _fixed(
            "dispute_rejected",
            "Contestation rejetée",
            "Votre contestation est rejetée : le passage est maintenu.",
        ),
    )
}
