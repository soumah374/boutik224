"""Tâches Celery des paiements."""

import logging
from collections import Counter
from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from . import boosts, providers, reconciliation, services, status_checks
from .models import Operator

logger = logging.getLogger(__name__)


@shared_task(name="apps.payments.tasks.expire_payment_orders")
def expire_payment_orders() -> None:
    """Expiration des commandes non payées (beat) ; rejouable sans effet de bord."""
    expired = services.expire_due_orders()
    if expired:
        logger.info("payment_orders_expired count=%s", expired)


@shared_task(name="apps.payments.tasks.process_boosts")
def process_boosts() -> None:
    """Boosts payés : attentes reprises, commandes terminées (beat, chaque minute) ; rejouable."""
    boosts.process_boosts()


@shared_task(name="apps.payments.tasks.check_pending_payments")
def check_pending_payments() -> None:
    """Interrogation de secours (beat, chaque minute) ; rejouable."""
    status_checks.check_pending()


@shared_task(name="apps.payments.tasks.report_yesterday")
def report_yesterday() -> None:
    """Écarts de la veille, par opérateur en service : nombre par nature, sans référence."""
    day = timezone.now().date() - timedelta(days=1)
    for operator in Operator.values:
        if providers.get_provider(operator) is None:
            continue
        if not reconciliation.has_statement(operator, day):
            logger.warning("payment_statement_missing operator=%s day=%s", operator, day)
            continue
        kinds = Counter(gap.kind for gap in reconciliation.gaps(operator, day))
        for kind, count in kinds.items():
            logger.error(
                "payment_reconciliation_gap operator=%s kind=%s count=%s day=%s",
                operator,
                kind,
                count,
                day,
            )
