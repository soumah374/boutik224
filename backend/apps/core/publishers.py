"""Publication des événements vers le broker (RabbitMQ via Celery)."""

from typing import Any, Protocol

from django.conf import settings
from django.utils.module_loading import import_string

DISPATCH_TASK = "apps.core.tasks.dispatch_event"


class EventPublisher(Protocol):
    def publish(self, event_id: str, event_type: str, payload: dict[str, Any]) -> None: ...


class CeleryEventPublisher:
    """Envoie l'événement au broker en tant que tâche de dispatch (queue dédiée)."""

    def publish(self, event_id: str, event_type: str, payload: dict[str, Any]) -> None:
        from config.celery import app

        app.send_task(
            DISPATCH_TASK,
            args=[event_id, event_type, payload],
            queue=settings.OUTBOX_EVENTS_QUEUE,
            task_id=event_id,
        )


def get_publisher() -> EventPublisher:
    publisher: EventPublisher = import_string(settings.OUTBOX_PUBLISHER)()
    return publisher
