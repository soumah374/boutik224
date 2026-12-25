"""Masquage des données sensibles dans les logs (téléphones guinéens, jetons, secrets).

Le masquage est appliqué à trois niveaux, tous idempotents :
- `RedactionFilter` sur chaque handler : message formaté, arguments, champs `extra`, traceback ;
- `RedactingJsonFormatter` : dernier filet de sécurité sur l'enregistrement JSON complet.

Logs : un numéro est masqué même collé à un point d'abréviation ou à un mot. Restent lisibles les
UUID, empreintes hexadécimales, dates, horodatages, IPv4 avec port, et montants avec devise.

Limites connues (voir docs/handoffs/BE-007.md et BE-014-b à d) : un numéro local de 9 chiffres
commençant par 6 sans séparateur (« 621234567 ») est masqué même si c'est en réalité un
identifiant ou un montant, de même qu'un montant « 650 000 000 » écrit sans devise, une liste
d'entiers de cette forme et, parfois, le début d'un montant voisin d'un numéro. Dans les logs, ne
sont pas détectés : les découpages inhabituels (« 6221 23 456 »), les séparateurs comme la virgule
ou le tiret typographique, un numéro suivi de lettres ni les fragments répartis entre plusieurs
champs. `mask_free_text` (texte saisi à la main) couvre tout découpage et tout voisinage. Les
chiffres décimaux de toute écriture sont reconnus. Les formes percent-encodées d'URL (%2B224…,
%20, %2E, %2D, double encodage) le sont SANS décoder le texte.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from collections.abc import Callable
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
# Après « chiffre. » (décimaux, adresses IP), seulement si la suite est écrite en groupes espacés.
_START_LOCAL = rf"(?:(?<![\w+.])|{_AFTER_ENCODED}|(?<=\d\.)(?=6\d{{2}}[\s-]))"
# +224 / 00224 puis 9 chiffres, séparateurs libres : l'indicatif limite les faux positifs.
# « +224 » est sans ambiguïté : reconnu même collé à un mot.
_PHONE_INTL = re.compile(
    rf"(?:{_LPAREN}?{_PLUS}224{_RPAREN}?|{_START}00224){_SEP}\d(?:{_SEP}\d){{8}}(?!\d)"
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
# « 6XX XXX XXX » est aussi l'écriture d'un montant : pas masqué s'il est suivi d'une devise. Sans
# devise il est masqué, quels que soient les nombres voisins (code HTTP, liste d'entiers, milliers).
_TRIPLETS = rf"6\d{{2}}(?:{_SPLIT}\d{{3}}){{2}}(?!\d)(?!{_CURRENCY})"
_PHONE_TRIPLETS = re.compile(rf"(?i){_START_LOCAL}\(?{_TRIPLETS}")
# Numéro collé à un mot (« au622… », « A_622… ») ou à un point d'abréviation (« Tél.622… »).
# Il doit terminer le mot (« abc621234567def » reste un identifiant) et ne jamais suivre
# « chiffre. » (décimaux, adresses IP).
_PHONE_GLUED = re.compile(
    rf"(?i)(?:(?<=[^\W\d])|(?<=[^\W\d_]\.))(?:(?:00)?224{_WIDE})?"
    rf"\(?(?:6\d{{2}}(?:{_WIDE}\d{{2}}){{3}}"
    rf"|6(?:{_SPLIT}\d{{2}}){{4}}"
    rf"|6\d(?:{_SPLIT}\d{{2}}){{2}}{_SPLIT}\d{{3}}"
    rf"|{_TRIPLETS})(?![^\W_])"
)

# Données techniques qui ressemblent à un numéro : laissées lisibles dans les logs.
_TOKEN_WINDOW = 140  # couvre un SHA-512 hexadécimal
_HEX_OR_DASH = re.compile(rf"[0-9A-Fa-f-]{{0,{_TOKEN_WINDOW}}}")
# UUID, ou empreinte d'une taille usuelle (MD5, SHA-1, SHA-2) : une suite hexadécimale d'une autre
# longueur ne protège pas le numéro qu'elle contient.
_UUID_OR_HASH = re.compile(
    r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"
    r"|(?:[0-9a-fA-F]{32}|[0-9a-fA-F]{40}|[0-9a-fA-F]{56}|[0-9a-fA-F]{64}"
    r"|[0-9a-fA-F]{96}|[0-9a-fA-F]{128})"
)
_DIGIT_OR_DOT = re.compile(r"[0-9.]{0,15}")
_PORT = re.compile(r":\d")

# Texte libre saisi par une personne : la confidentialité prime. Groupes de chiffres séparés par
# n'importe quels caractères non alphanumériques (virgule, tiret typographique…), collés ou non.
_DIGIT_RUN = re.compile(r"\+?\(?\d(?:[\W_]*\d)*")
_DIGITS = re.compile(r"\d+")
_NOT_DIGITS = re.compile(r"\D+")
_CURRENCY_AHEAD = re.compile(_CURRENCY, re.IGNORECASE)
_MOBILE_DIGITS = re.compile(r"(?:(?:00)?224)?6\d{8}")
_MAX_MOBILE_DIGITS = 14  # « 00224 » et neuf chiffres
# Numéro écrit comme d’habitude : « 622 12 34 56 » ou d’un bloc, indicatif à part ou non.
_USUAL_LAYOUT = re.compile(r"(?:(?:(?:00)?224 )?6\d\d \d\d \d\d \d\d|(?:(?:00)?224 ?)?6\d{8})")

# Texte publié (légende) : ce qui distingue un prix ou des cotes d'un numéro.
_PRICE_BEFORE = re.compile(r"(?i)\b(?:GNF|FG|prix|tarif)\s*[:=]?\s*$")
_PRICE_BEFORE_WINDOW = 40  # au-delà, les blancs séparent le mot du nombre ; borne aussi le coût
_PRICE_AFTER = re.compile(r"(?i)\s*(?:GNF|FG|FCFA|CFA|francs?)\b")
_AMOUNT_WITH_CURRENCY = re.compile(
    rf"(?i)(?:\d{{1,3}}(?:[\s.]\d{{3}}){{1,3}}|\d{{3,15}}){_PRICE_AFTER.pattern.removeprefix('(?i)')}"
)
_UNIT_AFTER = re.compile(r"\s*(?:mm|cm|kg|m²|m³)(?!\w)")
_TIMES = re.compile(r"[×*]")

# Les règles ci-dessous lisent du texte qu'un tiers peut choisir : chacune ne doit essayer qu'un
# point de départ par chaîne (`(?<!...)`, groupes possessifs ou atomiques) pour rester linéaire.
_KEY_CHAR = r"[A-Za-z0-9_-]"
_KEYWORD = (
    r"(?:token|password|passwd|secret|otp|api[_-]?key|apikey|authorization|cookie|"
    r"sessionid|csrftoken|jwt)"
)
# Nom de champ dont un des mots (séparés par « _ » ou « - ») est sensible.
_KEY = (
    rf"(?=(?:[A-Za-z0-9]*+[_-]++)*?{_KEYWORD}(?![A-Za-z0-9]))"
    rf"{_KEY_CHAR}++"
)
_JWT = re.compile(
    rf"(?<!{_KEY_CHAR})((?>{_KEY_CHAR}*?\b(?=eyJ)))"
    r"eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]*"
)
_BEARER = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
_KEY_VALUE = re.compile(
    rf"(?i)(?<!{_KEY_CHAR})({_KEY})([\"']?\s*[:=]\s*[\"']?)(?:(?:Bearer|Basic|Token)\s+)?([^\s,;&\"'}}]+)"
)
# Mot de passe d'une URL de connexion : scheme://utilisateur:motdepasse@hôte
_URL_CREDENTIALS = re.compile(r"(://[^\s:/@]*):([^\s@/]+)@")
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
# Chiffre décimal d'une autre écriture (arabe, persan, N'Ko, pleine chasse…).
_NON_ASCII_DIGIT = re.compile(r"(?![0-9])\d")


def _ascii_digits(text: str) -> str:
    """Le même texte, de même longueur, avec ses chiffres décimaux en ASCII."""
    if text.isascii():
        return text
    return _NON_ASCII_DIGIT.sub(lambda digit: str(unicodedata.decimal(digit.group())), text)


Span = tuple[int, int]


def _merged(spans: list[Span]) -> list[Span]:
    """Positions triées et disjointes couvrant la réunion de `spans`."""
    merged: list[Span] = []
    for start, end in sorted(spans):
        if merged and start < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def _log_spans(digits: str) -> list[Span]:
    """Positions des numéros écrits sous une des formes reconnues dans les logs.

    Des chiffres placés avant un numéro peuvent former avec son début une de ces formes : toutes
    les lectures sont cherchées sur le même texte et leur réunion est masquée. Rien n'est cherché
    à l'intérieur d'une lecture sûre : qui finit nettement (`_ends_clearly`), ou de la forme
    « 622 12 34 56 » sans commencer elle-même dans une autre.
    """
    usual = [
        match.span()
        for pattern in (_PHONE_224, _PHONE_LOCAL)
        for match in pattern.finditer(digits)
        if not _is_technical(match)
    ]
    others = []
    for pattern in (_PHONE_SPACED, _PHONE_TRIPLETS, _PHONE_GLUED):
        match = pattern.search(digits)
        while match:
            if not _is_technical(match):
                others.append(match.span())
            match = pattern.search(digits, match.start() + 1)
    covered = _inside(others, len(digits))
    sure = [match.span() for match in _PHONE_INTL.finditer(digits)]
    sure += [span for span in usual if not covered[span[0]]]
    within = _inside(sure, len(digits))
    sure += [
        span for span in (*usual, *others) if not within[span[0]] and _ends_clearly(digits, *span)
    ]
    within = _inside(sure, len(digits))
    return _merged([*sure, *usual, *(span for span in others if not within[span[0]])])


def _ends_clearly(text: str, start: int, end: int) -> bool:
    """Le même séparateur dans toute la lecture, un autre (ou rien) avant le chiffre suivant."""
    gaps = set(_NOT_DIGITS.findall(text[start:end].lstrip("(+")))
    following = _NOT_DIGITS.match(text, end)
    return len(gaps) == 1 and (following is None or following.group() not in gaps)


def _inside(spans: list[Span], length: int) -> bytearray:
    """Pour chaque position : 1 si elle est à l'intérieur (hors début) d'une des portions."""
    inside = bytearray(length + 1)
    for start, end in spans:
        inside[start + 1 : end] = b"\x01" * (end - start - 1)
    return inside


def _redact_secrets(text: str) -> str:
    text = _URL_CREDENTIALS.sub(rf"\1:{REDACTED}@", text)
    text = _QR_TOKEN_PATH.sub(rf"\1{REDACTED}", text)
    text = _JWT.sub(rf"\1{REDACTED}", text)
    text = _BEARER.sub(f"Bearer {REDACTED}", text)
    return _KEY_VALUE.sub(rf"\1\2{REDACTED}", text)


def redact_text(text: str) -> str:
    """Masque téléphones et jetons dans un texte libre."""
    text = _redact_secrets(text)
    return _replace_spans(text, _log_spans(_ascii_digits(text)))


def _surrounding(match: re.Match[str], characters: re.Pattern[str], width: int) -> str:
    """La correspondance étendue aux caractères voisins de la classe donnée (coût borné)."""
    text, (start, end) = match.string, match.span()
    before = characters.match(text[max(0, start - width) : start][::-1])
    after = characters.match(text, end)
    left = len(before.group()) if before else 0
    return text[start - left : after.end() if after else end]


def _is_ipv4(candidate: str) -> bool:
    parts = candidate.split(".")
    return len(parts) == 4 and all(p.isdigit() and int(p) <= 255 for p in parts)


def _is_technical(match: re.Match[str]) -> bool:
    """UUID, empreinte hexadécimale ou adresse IPv4 suivie de son port : à laisser lisible."""
    token = _surrounding(match, _HEX_OR_DASH, _TOKEN_WINDOW)
    if _UUID_OR_HASH.fullmatch(token.strip("-")):
        return True
    port = _PORT.match(match.string, match.end())
    return bool(port) and _is_ipv4(_surrounding(match, _DIGIT_OR_DOT, 15))


def mask_free_text(text: str) -> str:
    """Comme `redact_text`, pour un texte saisi à la main : la confidentialité prime.

    Plus strict que le masquage des logs : toute suite de groupes de chiffres voisins qui forme
    exactement un mobile guinéen est masquée, quels que soient les caractères autour et entre eux.
    Seule exception : un montant en groupes de trois chiffres suivi d'une devise.
    """
    text = _redact_secrets(text)
    digits = _ascii_digits(text)
    runs = _DIGIT_RUN.finditer(digits)
    spans = [span for run in runs for span in _number_spans(run, _never)]
    return _replace_spans(text, _merged([*_log_spans(digits), *spans]))


def _mobile_end(text: str, groups: list[re.Match[str]], first: int) -> int | None:
    """Indice du dernier groupe du mobile qui commence au groupe `first`, sinon None."""
    digits = ""
    for last in range(first, len(groups)):
        digits += groups[last].group()
        if len(digits) > _MAX_MOBILE_DIGITS:
            break
        if _MOBILE_DIGITS.fullmatch(digits):
            amount = all(len(g.group()) == 3 for g in groups[first : last + 1])
            return None if amount and _CURRENCY_AHEAD.match(text, groups[last].end()) else last
    return None


def _is_usual(groups: list[re.Match[str]]) -> bool:
    return bool(_USUAL_LAYOUT.fullmatch(" ".join(group.group() for group in groups)))


def _is_sure(text: str, groups: list[re.Match[str]], first: int, last: int) -> bool:
    """Numéro écrit comme d'habitude, ou dont le séparateur change juste après, sauf si ce
    changement est à l'intérieur d'un second numéro (« 621 662 421 660-24-25-40 »)."""
    if _is_usual(groups[first : last + 1]):
        return True
    if last + 1 == len(groups) or _usual_inside(text, groups, first, last) is not None:
        return False
    return _ends_clearly(text, groups[first].start(), groups[last].end())


def _widest_end(text: str, groups: list[re.Match[str]], first: int, last: int) -> int:
    """Étend le masque aux mobiles qui commencent à l'intérieur de celui trouvé.

    Des nombres placés avant un numéro peuvent former avec son début neuf chiffres : sans cette
    extension, la fin du numéro resterait visible. L'extension s'arrête à la première lecture sûre
    (« 622 612 345, 150 000 »), ou devant un montant avec sa devise.
    """
    if _is_sure(text, groups, first, last):
        return last
    inside = first + 1
    while inside <= last:
        if last + 1 < len(groups) and _AMOUNT_WITH_CURRENCY.match(text, groups[last + 1].start()):
            break
        other = _mobile_end(text, groups, inside)
        if other is not None:
            last = max(last, other)
            if _is_sure(text, groups, inside, other):
                break
        inside += 1
    return last


def _usual_inside(text: str, groups: list[re.Match[str]], first: int, last: int) -> int | None:
    """Premier groupe, après `first`, d'un numéro écrit comme d'habitude."""
    for inside in range(first + 1, last + 1):
        end = _mobile_end(text, groups, inside)
        if end is not None and _is_usual(groups[inside : end + 1]):
            return inside
    return None


def _never(text: str, groups: list[re.Match[str]], start: int) -> bool:
    return False


def _is_price_or_size(text: str, groups: list[re.Match[str]], start: int) -> bool:
    """Neuf chiffres en un bloc ou en groupes de trois, présentés comme un prix ou des cotes.
    Les autres découpages (« 622 12 34 56 »), et l'indicatif, restent toujours des numéros."""
    digits = "".join(group.group() for group in groups)
    triplets = all(len(group.group()) == 3 for group in groups)
    if len(digits) != 9 or not (triplets or len(groups) == 1) or text[start:][:1] == "+":
        return False
    end = groups[-1].end()
    between = (text[a.end() : b.start()] for a, b in zip(groups, groups[1:], strict=False))
    return bool(
        _PRICE_BEFORE.search(text, max(0, start - _PRICE_BEFORE_WINDOW), start)
        or _PRICE_AFTER.match(text, end)
        or _UNIT_AFTER.match(text, end)
        or (len(groups) > 1 and all(_TIMES.search(gap) for gap in between))
    )


def _number_spans(run: re.Match[str], keep: Callable[..., bool]) -> list[Span]:
    """Positions des mobiles d'une suite de groupes de chiffres."""
    text = run.string
    groups = list(_DIGITS.finditer(text, run.start(), run.end()))
    spans: list[Span] = []
    kept_from, first = run.start(), 0
    while first < len(groups):
        last = _mobile_end(text, groups, first)
        if last is None:
            first += 1
            continue
        start = groups[first].start()
        while start > kept_from and text[start - 1] in "(+":
            start -= 1
        if keep(text, groups[first : last + 1], start):
            # « Prix 600 000 622 12 34 56 » : le numéro commence dans ce qui semblait un prix.
            number = _usual_inside(text, groups, first, last)
            first = last + 1 if number is None else number
            continue
        last = _widest_end(text, groups, first, last)
        spans.append((start, groups[last].end()))
        kept_from = groups[last].end()
        first = last + 1
    return spans


def _replace_spans(text: str, spans: list[Span]) -> str:
    """`text` avec chaque position (triées, disjointes) remplacée par le masque."""
    pieces, begin = [], 0
    for start, stop in spans:
        pieces += [text[begin:start], PHONE_MASK]
        begin = stop
    return "".join([*pieces, text[begin:]])


def mask_phone_numbers(text: str) -> str:
    """Pour un texte publié : masque les numéros de mobile seulement (ni jetons ni mots-clés),
    en laissant les prix et les cotes. Les numéros sont reconnus quelle que soit l'écriture des
    chiffres ; le texte conservé reste tel que saisi."""
    shadow = _ascii_digits(text)
    # Indicatif d'abord : jamais un montant.
    spans = [match.span() for match in _PHONE_INTL.finditer(shadow)]
    text = _replace_spans(text, spans)
    shadow = _replace_spans(shadow, spans)
    spans = [
        span
        for run in _DIGIT_RUN.finditer(shadow)
        for span in _number_spans(run, _is_price_or_size)
    ]
    return _replace_spans(text, spans)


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
