"""Masquage des données sensibles dans les logs (téléphones guinéens, jetons, secrets).

Le masquage est appliqué à trois niveaux, tous idempotents :
- `RedactionFilter` sur chaque handler : message formaté, arguments, champs `extra`, traceback ;
- `RedactingJsonFormatter` : dernier filet de sécurité sur l'enregistrement JSON complet.

Limites connues (voir docs/handoffs/BE-007.md et BE-014-b.md) : un numéro local de 9 chiffres
commençant par 6 sans séparateur (« 621234567 ») est masqué même si c'est en réalité un identifiant
ou un montant, de même qu'un montant « 650 000 000 » écrit sans devise. Dans les logs, les
découpages inhabituels (« 6221 23 456 ») ou fragmentés entre plusieurs champs ne sont pas détectés ;
`mask_free_text` (texte saisi à la main) couvre tout découpage. Les formes percent-encodées d'URL
(%2B224…, %20, %2E, %2D, double encodage) sont reconnues SANS décoder le texte.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from pythonjsonlogger.json import JsonFormatter

REDACTED = "[REDACTED]"
PHONE_MASK = "[PHONE]"
_MAX_DEPTH = 6

# Caractères d'URL encodés (%XX, éventuellement doublement : %252B) : on ne décode JAMAIS le texte
# (un %0A décodé injecterait des lignes dans les logs), on reconnaît seulement les formes encodées.
_PCT = r"%(?:25)?"
_PLUS = rf"(?:\+|{_PCT}2[Bb])"
_LPAREN = rf"(?:\(|{_PCT}28)"
_RPAREN = rf"(?:\)|{_PCT}29)"
# Séparateurs : espace, point, tiret, « + » ou %20/%2E/%2D de query string, plus « _ », « / » et
# les caractères de largeur nulle (indicatif collé à un séparateur inhabituel).
_SEP = rf"(?:[\s.\-_/\u200b-\u200d\ufeff+]|{_PCT}(?:20|2[EeDd]))?"
# Début de numéro : pas au milieu d'un mot, mais permis juste après un caractère encodé (%20, %3D…).
_AFTER_ENCODED = r"(?<=%[0-9A-Fa-f]{2})"
_START = rf"(?:(?<!\w)|{_AFTER_ENCODED})"
_START_LOCAL = rf"(?:(?<![\w+.])|{_AFTER_ENCODED})"
# +224 / 00224 puis 9 chiffres, séparateurs libres : l'indicatif limite les faux positifs.
_PHONE_INTL = re.compile(
    rf"{_START}(?:{_LPAREN}?{_PLUS}224{_RPAREN}?|00224){_SEP}\d(?:{_SEP}\d){{8}}(?!\d)"
)
# 224 sans « + » : on exige la forme mobile (6XX XX XX XX ou 6XX XXX XXX) pour limiter les
# faux positifs.
_PHONE_224 = re.compile(
    rf"{_START_LOCAL}224{_SEP}6\d{{2}}(?:(?:{_SEP}\d{{2}}){{3}}|(?:{_SEP}\d{{3}}){{2}})(?!\d)"
)
# Numéro local : 6XX XX XX XX (9 chiffres, commence par 6).
_PHONE_LOCAL = re.compile(rf"{_START_LOCAL}6\d{{2}}(?:{_SEP}\d{{2}}){{3}}(?!\d)")

# Autres découpages d'un mobile (BE-014-b) : « 622 123 456 », « 6 22 12 34 56 », « 62 21 23 456 »,
# parenthèses et séparateurs répétés. Découpages explicites : pas de « neuf chiffres quelconques »,
# qui masquerait des dates et des identifiants.
_GAP = rf"(?:[\s.\-_/\u200b-\u200d\ufeff)]|{_PCT}(?:20|2[EeDd]))"
_WIDE = rf"{_GAP}{{0,3}}"
_SPLIT = rf"{_GAP}{{1,3}}"
_CURRENCY = r"\s*(?:GNF|FG|francs?)\b"
_PHONE_SPACED = re.compile(
    rf"{_START_LOCAL}\(?(?:6\d{{2}}(?:{_WIDE}\d{{2}}){{3}}"
    rf"|6(?:{_SPLIT}\d{{2}}){{4}}"
    rf"|6\d(?:{_SPLIT}\d{{2}}){{2}}{_SPLIT}\d{{3}})(?!\d)"
)
# « 6XX XXX XXX » est aussi l'écriture d'un montant : pas masqué s'il est suivi d'une devise ou
# précédé d'un groupe de milliers. Un montant de cette forme écrit sans devise est masqué.
_PHONE_TRIPLETS = re.compile(
    rf"(?i){_START_LOCAL}(?<!\d\s)\(?6\d{{2}}(?:{_SPLIT}\d{{3}}){{2}}(?!\d)(?!{_CURRENCY})"
)
# Texte libre saisi par une personne : toute suite de groupes formant exactement un mobile.
_DIGIT_RUN = re.compile(r"(?<![\w.])\+?\(?\d(?:[\s().+\-_/\u200b-\u200d\ufeff]*\d)*")
_MOBILE_DIGITS = re.compile(r"(?:(?:00)?224)?6\d{8}")
_MAX_MOBILE_DIGITS = 14  # « 00224 » et neuf chiffres

_KEY = (
    r"(?:[A-Za-z0-9]+[_-])*"
    r"(?:token|password|passwd|secret|otp|api[_-]?key|apikey|authorization|cookie|"
    r"sessionid|csrftoken|jwt)"
    r"(?:[_-][A-Za-z0-9]+)*"
)
_JWT = re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]*")
_BEARER = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
_KEY_VALUE = re.compile(
    rf"(?i)\b({_KEY})([\"']?\s*[:=]\s*[\"']?)(?:(?:Bearer|Basic|Token)\s+)?([^\s,;&\"'}}]+)"
)
# Mot de passe d'une URL de connexion : scheme://utilisateur:motdepasse@hôte
_URL_CREDENTIALS = re.compile(r"(\b[a-z][a-z0-9+.-]*://[^\s:/@]*):([^\s@/]+)@")
# Jeton de QR dans le chemin d'une URL (/q/<jeton>/) : secret, jamais journalisé (BE-023).
_QR_TOKEN_PATH = re.compile(r"(/q/)[^\s/?#\"']+")
_SENSITIVE_KEY = re.compile(rf"(?i)^{_KEY}$")
_PHONE_KEY = re.compile(r"(?i)phone|msisdn|telephone|mobile|^tel$|^gsm$")

# Champs des logs Celery (réception, succès, échec, retry) qui portent les arguments et le
# résultat d'une tâche : données personnelles, jetons, payloads d'événements. Jamais journalisés.
_CELERY_LOGGERS = ("celery.worker.strategy", "celery.app.trace")
_CELERY_TASK_FIELDS = ("args", "kwargs", "return_value")

_STANDARD_ATTRIBUTES = frozenset(
    {*logging.makeLogRecord({}).__dict__, "message", "asctime", "taskName", "request_id"}
)
_PRIMITIVES = (int, float, bool, type(None))


def redact_text(text: str) -> str:
    """Masque téléphones et jetons dans un texte libre."""
    text = _URL_CREDENTIALS.sub(rf"\1:{REDACTED}@", text)
    text = _QR_TOKEN_PATH.sub(rf"\1{REDACTED}", text)
    text = _JWT.sub(REDACTED, text)
    text = _BEARER.sub(f"Bearer {REDACTED}", text)
    text = _KEY_VALUE.sub(rf"\1\2{REDACTED}", text)
    text = _PHONE_INTL.sub(PHONE_MASK, text)
    text = _PHONE_224.sub(PHONE_MASK, text)
    text = _PHONE_LOCAL.sub(PHONE_MASK, text)
    text = _PHONE_SPACED.sub(PHONE_MASK, text)
    return _PHONE_TRIPLETS.sub(PHONE_MASK, text)


def mask_free_text(text: str) -> str:
    """Comme `redact_text`, pour un texte saisi à la main : aucun découpage de numéro ne passe.

    Plus strict que le masquage des logs : toute suite de groupes de chiffres voisins qui forme
    exactement un mobile guinéen est masquée (sauf suivie d'une devise).
    """
    return _DIGIT_RUN.sub(_mask_run, redact_text(text))


def _mobile_end(text: str, groups: list[re.Match[str]], first: int) -> int | None:
    """Indice du dernier groupe du mobile qui commence au groupe `first`, sinon None."""
    digits = ""
    for last in range(first, len(groups)):
        digits += groups[last].group()
        if len(digits) > _MAX_MOBILE_DIGITS:
            break
        if _MOBILE_DIGITS.fullmatch(digits):
            return None if re.match(_CURRENCY, text[groups[last].end() :], re.I) else last
    return None


def _mask_run(run: re.Match[str]) -> str:
    text = run.string
    groups = list(re.compile(r"\d+").finditer(text, run.start(), run.end()))
    pieces, kept_from, first = [], run.start(), 0
    while first < len(groups):
        last = _mobile_end(text, groups, first)
        if last is None:
            first += 1
            continue
        start = groups[first].start()
        while start > kept_from and text[start - 1] in "(+":
            start -= 1
        pieces += [text[kept_from:start], PHONE_MASK]
        kept_from, first = groups[last].end(), last + 1
    return "".join([*pieces, text[kept_from : run.end()]])


def redact_value(value: Any, key: str | None = None, depth: int = 0) -> Any:
    """Masque récursivement une valeur structurée ; la clé peut suffire à la rendre sensible."""
    if key is not None:
        if _SENSITIVE_KEY.match(key):
            return REDACTED
        if _PHONE_KEY.search(key) and not isinstance(value, dict | list | tuple):
            return PHONE_MASK
    if depth >= _MAX_DEPTH:
        return REDACTED
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, _PRIMITIVES):
        return value
    if isinstance(value, dict):
        return {k: redact_value(v, str(k), depth + 1) for k, v in value.items()}
    if isinstance(value, list | tuple | set | frozenset):
        return [redact_value(v, None, depth + 1) for v in value]
    return redact_text(str(value))


def _hide_celery_task_fields(record: logging.LogRecord) -> None:
    """Remplace arguments et résultat d'une tâche par `[REDACTED]`, dans le message et `data`.

    Celery passe le même dictionnaire en arguments du message et dans `extra={"data": ...}` ;
    on le copie avant de le modifier pour ne pas toucher à l'objet de Celery.
    """
    if not record.name.startswith(_CELERY_LOGGERS):
        return

    def hidden(fields: Any) -> Any:
        if not isinstance(fields, dict):
            return fields
        return {k: REDACTED if k in _CELERY_TASK_FIELDS else v for k, v in fields.items()}

    record.args = hidden(record.args)
    if "data" in record.__dict__:
        record.__dict__["data"] = hidden(record.__dict__["data"])


class RedactionFilter(logging.Filter):
    """Masque message, arguments, champs `extra` et traceback d'un enregistrement."""

    def filter(self, record: logging.LogRecord) -> bool:
        _hide_celery_task_fields(record)
        try:
            message = record.getMessage()
        except (TypeError, ValueError, KeyError):
            message = f"{record.msg!s} {record.args!s}"
        record.msg = redact_text(message)
        record.args = None
        for key in set(record.__dict__) - _STANDARD_ATTRIBUTES:
            record.__dict__[key] = redact_value(record.__dict__[key], key)
        if record.exc_info and not record.exc_text:
            record.exc_text = logging.Formatter().formatException(record.exc_info)
        if record.exc_text:
            record.exc_text = redact_text(record.exc_text)
        if record.stack_info:
            record.stack_info = redact_text(record.stack_info)
        return True


class RedactingJsonFormatter(JsonFormatter):
    """Formatteur JSON dont la sortie passe une dernière fois par le masquage."""

    def formatException(self, ei: Any) -> str:  # noqa: N802 - API logging
        return redact_text(super().formatException(ei))  # type: ignore[arg-type]

    def process_log_record(self, log_data: Any) -> Any:
        return redact_value(super().process_log_record(log_data))
