"""Journal d'audit (BE-067) : une lecture unique des traces, sans rien recopier.

Six sources écrivent chacune leur trace avec l'action ; elles sont fusionnées à la lecture, de la
plus récente à la plus ancienne. Position d'une ligne : (date, rang de la source, identifiant).
Coût : une requête par source et une pour les noms, quel que soit le volume.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.db.models import Q, QuerySet

from apps.accounts import selectors as account_selectors
from apps.core.log_filters import mask_free_text
from apps.core.models import AuditEntry

from .models import ModerationAction, ReferentialChange, SettingChange

BIGINT_MAX = 2**63 - 1
# Écritures de l'admin Django déjà tracées par leur service : leur historique ferait doublon.
_TRACED_BY_SERVICE = (
    Q(content_type__app_label="ambassadors")
    | Q(content_type__app_label="accounts", content_type__model="user")
    | Q(content_type__app_label="payments", content_type__model="paymentorder")
)
_ADMIN_FLAGS = {ADDITION: "admin.added", CHANGE: "admin.changed", DELETION: "admin.deleted"}


@dataclass(frozen=True)
class Position:
    at: datetime
    rank: int
    pk: int


@dataclass(frozen=True)
class Line:
    position: Position
    source: str
    actor_id: int
    action: str
    target_type: str
    target_id: str | None
    reason: str = ""
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Filters:
    actor_id: int | None = None
    target_type: str | None = None
    target_id: str | None = None


def _number(value: str | None) -> int | None:
    if value is None or not (value.isascii() and value.isdigit()):
        return None
    number = int(value)
    return number if number <= BIGINT_MAX else None


def _by_type(rows: QuerySet[Any], column: str, id_column: str, filters: Filters) -> QuerySet[Any]:
    """Cible désignée par une colonne de type et une colonne d'identifiant numérique."""
    if filters.target_type is None:
        return rows
    rows = rows.filter(**{column: filters.target_type})
    if filters.target_id is None:
        return rows
    number = _number(filters.target_id)
    return rows.none() if number is None else rows.filter(**{id_column: number})


# ------------------------------------------------------------------------------- les sources
def _audit(filters: Filters) -> QuerySet[Any]:
    return _by_type(AuditEntry.objects.all(), "target_type", "target_id", filters)


def _audit_line(row: AuditEntry) -> dict[str, Any]:
    return {
        "actor_id": row.actor_id,
        "action": row.action,
        "target_type": row.target_type,
        "target_id": None if row.target_id is None else str(row.target_id),
        "reason": row.reason,
        "details": row.details,
    }


def _moderation(filters: Filters) -> QuerySet[Any]:
    return _by_type(ModerationAction.objects.all(), "target", "target_id", filters)


def _moderation_line(row: ModerationAction) -> dict[str, Any]:
    return {
        "actor_id": row.moderator_id,
        "action": f"moderation.{row.action}",
        "target_type": row.target,
        "target_id": str(row.target_id),
        "reason": row.note,
        "details": {"motive": row.reason} if row.reason else {},
    }


def _settings(filters: Filters) -> QuerySet[Any]:
    rows = SettingChange.objects.all()
    duration = SettingChange.Kind.DURATION_CHANGED
    if filters.target_type == "duration":
        rows = rows.filter(kind=duration)
        return rows if filters.target_id is None else rows.filter(key=filters.target_id)
    if filters.target_type == "tariff":
        rows = rows.exclude(kind=duration)
        if filters.target_id is None:
            return rows
        number = _number(filters.target_id)
        return rows.none() if number is None else rows.filter(tariff_id=number)
    return rows if filters.target_type is None else rows.none()


def _settings_line(row: SettingChange) -> dict[str, Any]:
    duration = row.kind == SettingChange.Kind.DURATION_CHANGED
    return {
        "actor_id": row.author_id,
        "action": f"settings.{row.kind}",
        "target_type": "duration" if duration else "tariff",
        "target_id": row.key if duration else str(row.tariff_id),
        "reason": row.reason,
        "details": {"old_value": row.old_value, "new_value": row.new_value},
    }


def _referential(filters: Filters) -> QuerySet[Any]:
    rows = ReferentialChange.objects.all()
    if filters.target_type is None:
        return rows
    rows = rows.filter(kind=filters.target_type)
    return rows if filters.target_id is None else rows.filter(code=filters.target_id)


def _referential_line(row: ReferentialChange) -> dict[str, Any]:
    return {
        "actor_id": row.author_id,
        "action": f"referential.{row.action}",
        "target_type": row.kind,
        "target_id": row.code,
        "details": {"before": row.before, "after": row.after},
    }


def _otp(filters: Filters) -> QuerySet[Any]:
    rows = account_selectors.admin_otp_traces()
    if filters.target_type is None:
        return rows
    if filters.target_type != "account":
        return rows.none()
    if filters.target_id is None:
        return rows
    number = _number(filters.target_id)
    return rows.none() if number is None else rows.filter(account_id=number)


def _otp_line(row: Any) -> dict[str, Any]:
    # Ni l'empreinte ni les deux chiffres du numéro.
    return {
        "actor_id": row.actor_id,
        "action": f"otp.{row.outcome}",
        "target_type": "account",
        "target_id": None if row.account_id is None else str(row.account_id),
        "reason": row.reason,
    }


def _django_admin(filters: Filters) -> QuerySet[Any]:
    rows = LogEntry.objects.exclude(_TRACED_BY_SERVICE).select_related("content_type")
    if filters.target_type is None:
        return rows
    app, _, model = filters.target_type.partition(".")
    rows = rows.filter(content_type__app_label=app, content_type__model=model)
    return rows if filters.target_id is None else rows.filter(object_id=filters.target_id)


def _django_admin_line(row: LogEntry) -> dict[str, Any]:
    # Ni le libellé de l'objet ni le message : ils peuvent contenir des données saisies.
    kind = row.content_type
    return {
        "actor_id": row.user_id,
        "action": _ADMIN_FLAGS.get(row.action_flag, "admin.changed"),
        "target_type": "" if kind is None else f"{kind.app_label}.{kind.model}",
        "target_id": row.object_id,
    }


@dataclass(frozen=True)
class _Source:
    name: str
    rows: Callable[[Filters], QuerySet[Any]]
    line: Callable[[Any], dict[str, Any]]
    date: str = "created_at"
    actor: str = "actor_id"


# L'ordre fixe le rang : ne pas réordonner sans invalider les curseurs.
_SOURCES = (
    _Source("audit", _audit, _audit_line),
    _Source("moderation", _moderation, _moderation_line, actor="moderator_id"),
    _Source("settings", _settings, _settings_line, actor="author_id"),
    _Source("referential", _referential, _referential_line, actor="author_id"),
    _Source("otp", _otp, _otp_line),
    _Source("django_admin", _django_admin, _django_admin_line, date="action_time", actor="user_id"),
)
SOURCES = tuple(source.name for source in _SOURCES)


def _older(source: _Source, rank: int, after: Position) -> Q:
    same_instant = Q(**{source.date: after.at})
    if rank > after.rank:
        same_instant &= Q(pk__in=[])
    elif rank == after.rank:
        same_instant &= Q(pk__lt=after.pk)
    return Q(**{f"{source.date}__lt": after.at}) | same_instant


def lines(
    filters: Filters, *, source: str | None = None, after: Position | None = None, limit: int
) -> list[Line]:
    """Au plus `limit` lignes strictement plus anciennes que `after`."""
    found: list[Line] = []
    for rank, each in enumerate(_SOURCES):
        if source is not None and each.name != source:
            continue
        rows = each.rows(filters)
        if filters.actor_id is not None:
            rows = rows.filter(**{each.actor: filters.actor_id})
        if after is not None:
            rows = rows.filter(_older(each, rank, after))
        for row in rows.order_by(f"-{each.date}", "-pk")[:limit]:
            values = each.line(row)
            values["reason"] = mask_free_text(values.get("reason", ""))
            position = Position(getattr(row, each.date), rank, row.pk)
            found.append(Line(position=position, source=each.name, **values))
    found.sort(key=lambda line: (line.position.at, line.position.rank, line.position.pk))
    return found[::-1][:limit]


# Actions d'une personne du public sur son propre compte : son nom n'est pas reproduit.
_SELF_SERVICE = {AuditEntry.Action.ACCOUNT_BECAME_PRO}


def shown_name(line: Line, names: dict[int, str]) -> str:
    return "" if line.action in _SELF_SERVICE else names.get(line.actor_id, "")


def actor_names(found: list[Line]) -> dict[int, str]:
    return account_selectors.display_names(sorted({line.actor_id for line in found}))
