"""Interrogation de secours (BE-049) : les commandes lancées dont aucune notification n'a donné
l'issue. Une commande est réservée (prochaine date enregistrée) avant l'appel : deux workers ne
posent pas la même question, et aucun appel n'est fait dans une transaction."""

from __future__ import annotations

import logging
import time
from collections import Counter
from datetime import datetime, timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import F, Q
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.core.exceptions import DomainError

from . import metrics, providers, services
from .errors import PaymentStatusRefusedError, PaymentUnconfirmedError
from .models import Operator, PaymentOrder

logger = logging.getLogger(__name__)

FIRST_CHECK = timedelta(minutes=2)
# (âge de la commande, attente avant la question suivante) : les 15 minutes de paiement, puis de
# moins en moins souvent. Un paiement tardif reste possible.
DELAYS = (
    (timedelta(minutes=15), timedelta(minutes=2)),
    (timedelta(hours=1), timedelta(minutes=5)),
    (timedelta(days=1), timedelta(hours=1)),
)
LAST_DELAY = timedelta(hours=6)
# Confirmation incohérente : déjà en anomalie, redemander souvent ne ferait que répéter l'alerte.
ANOMALY_DELAY = timedelta(days=1)
# La tâche passe chaque minute : elle s'arrête avant la suivante, un appel lent compris.
PASS_SECONDS = 30
# Échecs de suite d'un opérateur avant de le laisser tranquille jusqu'au passage suivant.
MAX_FAILURES = 3
_ASKABLE = (PaymentOrder.Status.PENDING, PaymentOrder.Status.EXPIRED)


def _delay(age: timedelta) -> timedelta:
    return next((delay for limit, delay in DELAYS if age < limit), LAST_DELAY)


def _oldest_order(now: datetime) -> datetime:
    return now - timedelta(days=int(settings.PAYMENT_CHECK_MAX_DAYS))


@transaction.atomic
def _claim(operators: list[str]) -> PaymentOrder | None:
    now = timezone.now()
    due = Q(next_check_at__lte=now) | Q(next_check_at=None, started_at__lte=now - FIRST_CHECK)
    order = (
        PaymentOrder.objects.select_for_update(skip_locked=True)
        .annotate(started_at=Coalesce("initiated_at", "status_changed_at"))
        .filter(
            due,
            status__in=_ASKABLE,
            operator__in=operators,
            initiation_reference__isnull=False,
        )
        # Trop ancienne, mais jamais demandée (tâche arrêtée, opérateur désactivé) : une fois.
        .filter(Q(created_at__gt=_oldest_order(now)) | Q(next_check_at=None))
        .order_by(F("next_check_at").asc(nulls_first=True), "pk")
        .first()
    )
    if order is not None:
        order.next_check_at = now + _delay(now - order.created_at)
        order.save(update_fields=["next_check_at"])
    return order


def _ask(order: PaymentOrder) -> str:
    try:
        return str(services.refresh_order_status(order.pk).status)
    except PaymentStatusRefusedError:
        return "refused"
    except PaymentUnconfirmedError:
        return "unavailable"
    except DomainError as exc:  # confirmation incohérente, déjà enregistrée en anomalie
        later = timezone.now() + ANOMALY_DELAY
        PaymentOrder.objects.filter(pk=order.pk).update(next_check_at=later)
        return exc.code
    except Exception as exc:  # une commande n'arrête pas les autres ; type seul, jamais le détail
        logger.error("payment_check_failed order=%s error=%s", order.pk, type(exc).__name__)
        return "error"


def check_pending() -> None:
    operators = [value for value in Operator.values if providers.get_provider(value) is not None]
    failures: Counter[str] = Counter()
    deadline = time.monotonic() + PASS_SECONDS
    while operators and time.monotonic() < deadline:
        order = _claim(operators)
        if order is None:
            break
        outcome = _ask(order)
        metrics.CHECKS.labels(operator=order.operator, outcome=outcome).inc()
        failures[order.operator] = failures[order.operator] + 1 if outcome == "unavailable" else 0
        if failures[order.operator] >= MAX_FAILURES:
            logger.error("payment_operator_unavailable operator=%s", order.operator)
            operators.remove(order.operator)
    _give_up()


@transaction.atomic
def _give_up() -> None:
    """Commandes trop anciennes : plus rien à demander, le jeton de l'opérateur est oublié. Un
    débit éventuel se verra au rapprochement."""
    old = PaymentOrder.objects.select_for_update(skip_locked=True).filter(
        status=PaymentOrder.Status.EXPIRED,
        initiation_reference__isnull=False,
        next_check_at__lte=timezone.now(),
        created_at__lte=_oldest_order(timezone.now()),
    )
    for order in old.order_by("pk")[: services.EXPIRY_BATCH_SIZE]:
        order.initiation_reference = order.payment_url = ""
        order.save(update_fields=["initiation_reference", "payment_url"])
        logger.warning("payment_check_given_up order=%s", order.pk)
