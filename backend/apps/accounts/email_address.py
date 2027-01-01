"""Adresse e-mail (BE-014-a) : normalisation prudente, clé d'unicité et masquage.

- L'adresse est GARDÉE telle que saisie (partie locale comprise) : c'est là que les codes
  partent, jamais vers une variante. Seuls les espaces autour sont retirés et le domaine, que le
  DNS compare sans casse, passe en minuscules.
- Unicité : sans la casse. En théorie `Awa@` et `awa@` peuvent être deux boîtes ; aucun
  fournisseur courant ne les distingue, et la seule conséquence est que la seconde ne peut pas
  être liée à un autre compte. Les points et les suffixes « +… » ne sont jamais rapprochés.
- Hors ASCII : refusé (partie locale comme domaine). Pas de conversion : les correspondances
  Unicode rapprochent des boîtes distinctes (homographes, « ß » et « ss »). Un domaine accentué
  se saisit sous sa forme « xn-- ».
- Ni guillemets, ni chevrons, ni virgule, ni caractère de contrôle : l'adresse va telle quelle
  dans un en-tête de message.
"""

from __future__ import annotations

import re

MAX_EMAIL_LENGTH = 254
MAX_LOCAL_LENGTH = 64
INVALID_EMAIL_MESSAGE = "Adresse e-mail invalide."

_ATOM = r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+"
_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
_TOP_LABEL = r"(?:[A-Za-z]{2,63}|[Xx][Nn]--[A-Za-z0-9-]{1,58}[A-Za-z0-9])"
_ADDRESS = re.compile(rf"({_ATOM}(?:\.{_ATOM})*)@((?:{_LABEL}\.)+{_TOP_LABEL})")


class EmailAddressError(ValueError):
    """Adresse refusée. Le message ne la recopie jamais."""

    def __init__(self) -> None:
        super().__init__(INVALID_EMAIL_MESSAGE)


def normalize_email(value: object) -> str:
    if not isinstance(value, str):
        raise EmailAddressError()
    text = value.strip()
    if len(text) > MAX_EMAIL_LENGTH or not text.isascii():
        raise EmailAddressError()
    match = _ADDRESS.fullmatch(text)
    if match is None or len(match[1]) > MAX_LOCAL_LENGTH:
        raise EmailAddressError()
    return f"{match[1]}@{match[2].lower()}"


def email_lookup_key(value: str) -> str:
    """Valeur empreintée (unicité et recherche), d'un domaine distinct de celui des numéros."""
    return f"email:{normalize_email(value).lower()}"


def mask_email(value: str | None) -> str | None:
    """`m***@e***.com` : ni la boîte ni le nom de domaine."""
    if not value or "@" not in value:
        return None
    local, _, domain = value.partition("@")
    return f"{local[:1]}***@{domain[:1]}***.{domain.rpartition('.')[2]}"
