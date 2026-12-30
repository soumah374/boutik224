"""apps.shops.tasks."""

from celery import shared_task


@shared_task(name="apps.shops.tasks.publish_audience")
def publish_audience() -> None:
    """À écrire."""
