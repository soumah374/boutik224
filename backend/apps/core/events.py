"""Registre des consommateurs d'événements (un type d'événement → N handlers)."""

from collections import defaultdict
from collections.abc import Callable
from typing import Any

EventHandler = Callable[[str, dict[str, Any]], None]

_handlers: dict[str, list[EventHandler]] = defaultdict(list)


def register_handler(event_type: str) -> Callable[[EventHandler], EventHandler]:
    """Décorateur : enregistre un handler `(event_id, payload)` pour un type d'événement."""

    def decorator(func: EventHandler) -> EventHandler:
        _handlers[event_type].append(func)
        return func

    return decorator


def handlers_for(event_type: str) -> list[EventHandler]:
    return list(_handlers.get(event_type, []))


def clear_handlers() -> None:
    """Vide le registre (tests uniquement)."""
    _handlers.clear()
