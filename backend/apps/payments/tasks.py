"""Tâches Celery des paiements."""

import logging

from celery import shared_task

from . import services

logger = logging.getLogger(__name__)


@shared_task(name="apps.payments.tasks.expire_payment_orders")
def expire_payment_orders() -> None:
    """Expiration des commandes non payées (beat) ; rejouable sans effet de bord."""
    expired = services.expire_due_orders()
    if expired:
        logger.info("payment_orders_expired count=%s", expired)
