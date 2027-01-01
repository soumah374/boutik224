"""Consommateurs d'événements du module accounts."""

from __future__ import annotations

from typing import Any

from apps.core.events import register_handler

from . import email_notices

EMAIL_CHANGED = "account.email_changed"


@register_handler(EMAIL_CHANGED)
def notify_phone_of_email_change(event_id: str, payload: dict[str, Any]) -> None:
    email_notices.notify_phone(int(payload["notice_id"]))


@register_handler(EMAIL_CHANGED)
def notify_previous_address(event_id: str, payload: dict[str, Any]) -> None:
    """Publie seulement : le SMTP ne retarde pas la file des événements, partagée avec les SMS."""
    from . import tasks  # import différé : tasks importe les services

    tasks.send_previous_address_notice.apply_async(args=[int(payload["notice_id"])])
