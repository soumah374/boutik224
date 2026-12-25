"""Nettoyage d'un texte saisi à la main puis publié (légendes, descriptions)."""

import re
import unicodedata

from .log_filters import mask_phone_numbers

_JOINER = "\u200d"  # assemble les séquences d'émojis (famille, métiers)
# Caractères sans dessin que leur catégorie Unicode ne signale pas comme format (Cf).
_BLANK_LOOKALIKES = frozenset("\u034f\u115f\u1160\u17b4\u17b5\u2800\u3164\uffa0")


def _joins_emoji(text: str, index: int) -> bool:
    before, after = text[index - 1 : index], text[index + 1 : index + 2]
    return (
        bool(before and after)
        and (unicodedata.category(before) in ("So", "Sk") or before == "\ufe0f")
        and unicodedata.category(after) == "So"
    )


def _visible(char: str) -> str:
    """Formes de compatibilité (pleine chasse, chiffres « mathématiques ») ramenées à l'ordinaire.
    Les chiffres d'une écriture (adlam, n'ko, arabe...) ne sont pas transcrits."""
    decorated_digit = unicodedata.category(char) == "Nd" and unicodedata.decomposition(char)
    if decorated_digit or "\uff01" <= char <= "\uff5e":
        return unicodedata.normalize("NFKC", char)
    return char


def clean_public_text(text: str) -> str:
    """Retire les caractères invisibles ou qui changent le sens d'écriture, ramène les formes de
    compatibilité à l'ordinaire, réunit les blancs. Le reste (« m² », « ½ ») est intact."""
    kept = []
    for index, char in enumerate(text):
        if char == _JOINER and _joins_emoji(text, index):
            kept.append(char)
        elif unicodedata.category(char) != "Cf" and char not in _BLANK_LOOKALIKES:
            kept.append(_visible(char))
    return " ".join("".join(kept).split())


_BLANK_LINES = re.compile(r"\n{3,}")


def clean_public_paragraphs(text: str, max_length: int) -> str:
    """Texte brut sur plusieurs lignes : nettoyé ligne par ligne, numéros de téléphone masqués."""
    lines = "\n".join(clean_public_text(line) for line in text.splitlines())
    joined = _BLANK_LINES.sub("\n\n", lines).strip()
    return mask_phone_numbers(joined)[:max_length].strip()
