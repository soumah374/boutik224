"""Consommateurs d'événements du module : `media.uploaded` lance le traitement des miniatures."""

from typing import Any

from apps.core.events import register_handler

from .tasks import process_media


@register_handler("media.uploaded")
def on_media_uploaded(event_id: str, payload: dict[str, Any]) -> None:
    process_media.delay(str(payload["media_id"]))
