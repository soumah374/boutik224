"""Écriture du journal d'audit (BE-067), dans la transaction de l'action."""

from typing import Any

from django.db import connection

from .log_filters import mask_free_text
from .models import AuditEntry

Action = AuditEntry.Action
REASON_MAX_LENGTH = 500


def record(
    actor_id: int,
    action: str,
    *,
    target_type: str,
    target_id: int | None = None,
    reason: str = "",
    details: dict[str, Any] | None = None,
) -> AuditEntry:
    """`details` : identifiants et valeurs de paramètres seulement. Le motif est masqué de tout
    numéro. À appeler dans la transaction de l'action : sans action, pas de trace."""
    if not connection.in_atomic_block:
        raise RuntimeError("journal.record() doit être appelé dans la transaction de l'action.")
    return AuditEntry.objects.create(
        actor_id=actor_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        reason=mask_free_text(reason.strip())[:REASON_MAX_LENGTH],
        details=details or {},
    )


def last_details(action: str, *, target_type: str, target_id: int) -> dict[str, Any]:
    """`details` de la dernière entrée de ce type sur cette cible ; vide si aucune."""
    rows = AuditEntry.objects.filter(action=action, target_type=target_type, target_id=target_id)
    return rows.order_by("-pk").values_list("details", flat=True).first() or {}
