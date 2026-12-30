"""Tâches Celery des vitrines."""

from celery import shared_task

from . import audience


@shared_task(name="apps.shops.tasks.publish_audience")
def publish_audience() -> None:
    """Chaque minute : publie les totaux de fréquentation modifiés."""
    audience.publish_totals()
