"""Tâches Celery de la fidélité."""

from celery import shared_task

from . import reward_services


@shared_task(name="apps.loyalty.tasks.expire_rewards")
def expire_rewards() -> int:
    """Passage périodique (beat)."""
    return reward_services.expire_rewards()


@shared_task(name="apps.loyalty.tasks.close_inactive_cards")
def close_inactive_cards() -> int:
    """Passage périodique (beat)."""
    return reward_services.close_inactive_cards()
