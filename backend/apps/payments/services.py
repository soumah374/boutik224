"""Logique métier des paiements. Les vues et les adaptateurs n'écrivent que par ce module."""

from __future__ import annotations

import ipaddress
import logging
import re
import uuid
from collections.abc import Mapping
from contextlib import suppress
from datetime import timedelta
from typing import NoReturn

import redis
from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.core.exceptions import DomainError, RateLimitedError
from apps.core.outbox import publish_event
from apps.core.rate_limit import hit
from apps.listings import listing_services
from apps.referentials import selectors as referential_selectors

from . import metrics, providers, selectors
from .errors import (
    CurrencyMismatchError,
    ForbiddenSourceError,
    IdempotencyConflictError,
    InvalidOrderError,
    InvalidOrderTransitionError,
    InvalidSignatureError,
    OperatorUnavailableError,
    OrderAccountDeletedError,
    OrderExpiredError,
    OrderNotFoundError,
    OrderNotPayableError,
    PayloadTooLargeError,
    PaymentAmountMismatchError,
    PaymentInitiationFailedError,
    PaymentInitiationUnknownError,
    PaymentReferenceConflictError,
    PaymentUnconfirmedError,
    PriceUnavailableError,
    UnreadableNotificationError,
    UnusableConfirmationError,
)
from .models import Operator, PaymentAnomaly, PaymentOrder, Product

logger = logging.getLogger(__name__)

EVENT_ORDER_PAID = "payment.order_paid"
EVENT_VERSION = 1
CURRENCY = "GNF"
MERCHANT_PREFIX = "BTK-"
_MERCHANT_REFERENCE = re.compile(rf"{MERCHANT_PREFIX}([0-9]{{1,18}})")
WEBHOOK_MAX_BYTES = 16 * 1024
EXPIRY_BATCH_SIZE = 500
_PROVIDER_REFERENCE = re.compile(r"[A-Za-z0-9._:-]{1,100}")
_MAX_AMOUNT = 2**63 - 1
_Status = PaymentOrder.Status
_PAID_STATES = PaymentOrder.PAID_STATES


def _enforce_quota(user_id: int) -> None:
    try:
        result = hit(
            f"payments:order:quota:user:{user_id}",
            limit=int(settings.PAYMENT_ORDER_LIMIT),
            window_seconds=int(settings.PAYMENT_ORDER_WINDOW_SECONDS),
        )
    except redis.RedisError:  # aucune somme n'est engagée à la création
        logger.error("payment_order_quota_unavailable")
        return
    if not result.allowed:
        raise RateLimitedError(retry_after=result.retry_after)


@transaction.atomic
def create_order(
    buyer: User,
    *,
    idempotency_key: uuid.UUID,
    product: str,
    listing_id: int,
    duration_days: int,
    commune: str,
    operator: str,
) -> tuple[PaymentOrder, bool]:
    """Commande au tarif en vigueur. Renvoie (commande, créée) : la même clé avec la même demande
    renvoie la commande existante, quelles que soient les conditions depuis."""
    # Verrou du compte : une demande à la fois par acheteur, et jamais après sa suppression.
    live = User.objects.select_for_update().filter(pk=buyer.pk, anonymized_at__isnull=True)
    if live.first() is None:
        raise OrderAccountDeletedError()
    existing = selectors.order_by_key(buyer.pk, idempotency_key)
    if existing is not None:
        asked = (product, listing_id, duration_days, commune, operator)
        stored = (
            existing.product,
            existing.target_id,
            existing.duration_days,
            existing.commune.code if existing.commune else None,
            existing.operator,
        )
        if asked != stored:
            raise IdempotencyConflictError()
        return existing, False
    if product != Product.LISTING_BOOST:
        raise InvalidOrderError(details={"product": ["Ce produit n'est pas encore en vente."]})
    zone = referential_selectors.active_commune(commune)
    if zone is None:
        raise InvalidOrderError(details={"commune": ["Commune inconnue."]})
    _enforce_quota(buyer.pk)
    listing_services.check_boostable(buyer.pk, listing_id)
    now = timezone.now()
    tariff = selectors.tariff_in_force(
        product, duration_days=duration_days, commune_id=zone.pk, at=now
    )
    if tariff is None:
        raise PriceUnavailableError()
    order = PaymentOrder.objects.create(
        buyer=buyer,
        product=product,
        target_id=listing_id,
        commune=zone,
        amount=tariff.amount,
        duration_days=duration_days,
        operator=operator,
        idempotency_key=idempotency_key,
        created_at=now,
        status_changed_at=now,
        expires_at=now + timedelta(seconds=int(settings.PAYMENT_ORDER_TTL_SECONDS)),
    )
    return order, True


# ------------------------------------------------------------- expiration (15 minutes)
def expire_due_orders(
    *, buyer_id: int | None = None, order_id: int | None = None, batch_size: int = EXPIRY_BATCH_SIZE
) -> int:
    """Expire les commandes dont le délai est dépassé, par lots. Une commande tenue par une autre
    écriture est sautée : la tâche n'attend ni n'écrase personne. Rejouable."""
    due = PaymentOrder.objects.filter(
        status__in=PaymentOrder.OPEN_STATES, expires_at__lte=timezone.now()
    )
    if buyer_id is not None:
        due = due.filter(buyer_id=buyer_id)
    if order_id is not None:
        due = due.filter(pk=order_id)
    total = 0
    while True:
        with transaction.atomic():
            batch = list(due.select_for_update(skip_locked=True).order_by("pk")[:batch_size])
            for order in batch:
                order.transition_to(_Status.EXPIRED)
        total += len(batch)
        if len(batch) < batch_size:
            return total


# ------------------------------------------------------------- lancement du paiement (BE-046)
def merchant_reference(order: PaymentOrder) -> str:
    return f"{MERCHANT_PREFIX}{order.pk}"


def _initiation_request(order: PaymentOrder) -> providers.InitiationRequest:
    """Tout vient du serveur et de la configuration, rien de la requête."""
    back = f"{settings.PAYMENT_RETURN_URL}?order={order.pk}"
    webhook = reverse("payment-webhook", args=[order.operator])
    return providers.InitiationRequest(
        merchant_reference=merchant_reference(order),
        amount=order.amount,
        currency=CURRENCY,
        return_url=back,
        cancel_url=f"{back}&cancelled=1",
        notification_url=f"{settings.PUBLIC_BASE_URL}{webhook}",
    )


def pay_order(buyer_id: int, order_id: int) -> PaymentOrder:
    """Lance le paiement, une seule fois par commande, hors de toute transaction. La commande est
    mise en attente AVANT l'appel : un résultat inconnu reste interrogeable et jamais renvoyé."""
    order, provider, refusal = _claim_initiation(buyer_id, order_id)
    if refusal is not None:  # levée hors transaction : l'expiration reste enregistrée
        raise refusal
    if provider is None:  # déjà lancé : même page de paiement
        return order
    try:
        result = provider.initiate(_initiation_request(order))
    except providers.ProviderRejected as exc:
        logger.error("payment_initiation_refused order=%s reason=%s", order.pk, exc)
        with suppress(InvalidOrderTransitionError):  # confirmée entre-temps
            mark_failed(order.pk)
        raise PaymentInitiationFailedError() from None
    except providers.ProviderUncertain as exc:
        logger.error("payment_initiation_unknown order=%s reason=%s", order.pk, exc)
        raise PaymentInitiationUnknownError() from None
    try:
        return mark_pending(
            order.pk, initiation_reference=result.reference, payment_url=result.payment_url
        )
    except InvalidOrderTransitionError:  # échec notifié avant la réponse d'initiation
        raise OrderNotPayableError() from None


def _claim_initiation(
    buyer_id: int, order_id: int
) -> tuple[PaymentOrder, providers.PaymentProvider | None, Exception | None]:
    """Réserve le droit d'appeler l'opérateur : le fournisseur n'est rendu qu'à un seul appel."""
    with transaction.atomic(durable=True):
        order = (
            PaymentOrder.objects.select_for_update().filter(pk=order_id, buyer_id=buyer_id).first()
        )
        if order is None:
            raise OrderNotFoundError()
        if order.is_due():
            order.transition_to(_Status.EXPIRED)
        if order.status == _Status.EXPIRED:
            return order, None, OrderExpiredError()
        if order.status == _Status.PENDING:
            unknown = None if order.payment_url else PaymentInitiationUnknownError()
            return order, None, unknown
        if order.status != _Status.CREATED:
            return order, None, OrderNotPayableError()
        provider = providers.get_provider(order.operator)
        if provider is None:
            return order, None, OperatorUnavailableError()
        order.transition_to(_Status.PENDING)
    return order, provider, None


# ------------------------------------------------------- service des adaptateurs (BE-046/047)
# Appelés hors de toute transaction (`durable`) : une expiration ou une anomalie constatée reste
# enregistrée même quand l'appel est ensuite refusé.
def _lock(order_id: int) -> PaymentOrder:
    order = PaymentOrder.objects.select_for_update().filter(pk=order_id).first()
    if order is None:
        raise OrderNotFoundError()
    return order


def is_reference(reference: str) -> bool:
    return bool(_PROVIDER_REFERENCE.fullmatch(reference))


def _reference_taken(order: PaymentOrder, reference: str) -> bool:
    others = PaymentOrder.objects.exclude(pk=order.pk).filter(operator=order.operator)
    return others.filter(
        Q(provider_reference=reference) | Q(initiation_reference=reference)
    ).exists()


def mark_pending(
    order_id: int, *, initiation_reference: str = "", payment_url: str = ""
) -> PaymentOrder:
    """Paiement lancé chez l'opérateur. La référence d'initiation est enregistrée même arrivée
    tard (commande déjà en attente, payée ou expirée) ; elle ne change jamais ensuite."""
    try:
        order, refusal = _record_initiation(order_id, initiation_reference, payment_url)
    except IntegrityError:  # référence prise entre-temps : visible au second passage
        order, refusal = _record_initiation(order_id, initiation_reference, payment_url)
    if refusal is not None:  # levée hors transaction : l'expiration et la référence restent
        raise refusal
    return order


def _record_initiation(
    order_id: int, reference: str, payment_url: str
) -> tuple[PaymentOrder, Exception | None]:
    with transaction.atomic(durable=True):
        order = _lock(order_id)
        if reference:
            if order.initiation_reference not in ("", reference) or _reference_taken(
                order, reference
            ):
                raise PaymentReferenceConflictError()
            order.initiation_reference = reference
        if payment_url:
            order.payment_url = payment_url
        order.save(update_fields=["initiation_reference", "payment_url"])
        if order.is_due():
            order.transition_to(_Status.EXPIRED)
        if order.status == _Status.CREATED:
            order.transition_to(_Status.PENDING)
        if order.status == _Status.EXPIRED:
            return order, OrderExpiredError()
        if order.status == _Status.FAILED:
            details = {"from": str(order.status), "to": str(_Status.PENDING)}
            return order, InvalidOrderTransitionError(details=details)
    return order, None


def _paid_anomaly(order: PaymentOrder, amount: int, reference: str) -> str | None:
    if amount != order.amount:
        return PaymentAnomaly.Kind.AMOUNT_MISMATCH
    if order.status in _PAID_STATES:
        same = reference in (order.provider_reference, order.initiation_reference)
        return None if same else PaymentAnomaly.Kind.SECOND_PAYMENT
    if _reference_taken(order, reference):
        return PaymentAnomaly.Kind.REFERENCE_REUSED
    return None


def _confirm(order: PaymentOrder, reference: str) -> None:
    """Argent débité : la commande passe à « payée », même expirée ou échouée (`paid_late`)."""
    if order.is_due():
        order.transition_to(_Status.EXPIRED)
    elif order.status == _Status.CREATED:
        order.transition_to(_Status.PENDING)
    order.provider_reference = reference
    order.save(update_fields=["provider_reference"])
    order.transition_to(_Status.PAID)
    publish_event(EVENT_ORDER_PAID, {"version": EVENT_VERSION, "order_id": order.pk})
    if order.paid_late:
        logger.warning("payment_paid_late order=%s", order.pk)


def mark_paid(order_id: int, *, amount: int, provider_reference: str) -> PaymentOrder:
    """Confirmation de l'opérateur, montant contrôlé. Rejouable avec la même référence. Une
    confirmation incohérente ou inexploitable est enregistrée (`PaymentAnomaly`) puis refusée."""
    try:
        order, kind = _settle(order_id, amount, provider_reference)
    except IntegrityError:  # même référence confirmée en même temps sur une autre commande
        order, kind = _settle(order_id, amount, provider_reference)
    if kind is None:
        return order
    _alert_anomaly(order_id, kind)
    if kind == PaymentAnomaly.Kind.AMOUNT_MISMATCH:
        raise PaymentAmountMismatchError()
    if kind == PaymentAnomaly.Kind.UNUSABLE_CONFIRMATION:
        raise UnusableConfirmationError()
    raise PaymentReferenceConflictError()


def _alert_anomaly(order_id: int, kind: str) -> None:
    metrics.ANOMALIES.labels(kind=kind).inc()
    logger.error("payment_anomaly order=%s kind=%s", order_id, kind)


def _settle(order_id: int, amount: int, reference: str) -> tuple[PaymentOrder, str | None]:
    in_range = 0 <= amount <= _MAX_AMOUNT
    usable = in_range and is_reference(reference)
    with transaction.atomic(durable=True):
        order = _lock(order_id)
        kind = (
            _paid_anomaly(order, amount, reference)
            if usable
            else PaymentAnomaly.Kind.UNUSABLE_CONFIRMATION
        )
        if kind is not None:
            # Une référence hors format n'est pas conservée : elle pourrait contenir un numéro.
            record_anomaly(order, kind, reference if usable else "", amount if in_range else 0)
        elif order.status not in _PAID_STATES:
            _confirm(order, reference)
    return order, kind


def record_anomaly(order: PaymentOrder, kind: str, reference: str, amount: int) -> None:
    PaymentAnomaly.objects.get_or_create(
        order=order, kind=kind, provider_reference=reference, amount=amount
    )


def mark_failed(order_id: int) -> PaymentOrder:
    """Paiement refusé ou abandonné. Sans effet si la commande a déjà échoué ou expiré."""
    with transaction.atomic(durable=True):
        order = _lock(order_id)
        if order.is_due():
            order.transition_to(_Status.EXPIRED)
        elif order.status not in (_Status.FAILED, _Status.EXPIRED):
            order.transition_to(_Status.FAILED)
    return order


# ------------------------------------------------- notifications et interrogation (BE-046/049)
def handle_webhook(operator: str, body: bytes, headers: Mapping[str, str], source_ip: str) -> None:
    """Notification d'un opérateur. Rejouable : un doublon ne change rien et réussit de même.
    Tout refus est compté et journalisé (sans le contenu reçu)."""
    if operator not in Operator.values:  # jamais une étiquette de métrique venue de l'URL
        raise OrderNotFoundError()
    try:
        _process_notification(operator, body, headers, source_ip)
    except DomainError as exc:
        metrics.WEBHOOKS.labels(operator=operator, outcome=exc.code).inc()
        logger.error("payment_webhook_refused operator=%s reason=%s", operator, exc.code)
        raise
    metrics.WEBHOOKS.labels(operator=operator, outcome="accepted").inc()


def _process_notification(
    operator: str, body: bytes, headers: Mapping[str, str], source_ip: str
) -> None:
    provider = providers.get_provider(operator)
    if provider is None:
        raise OperatorUnavailableError()
    if not _source_allowed(source_ip, provider.allowed_networks):
        raise ForbiddenSourceError()
    if len(body) > WEBHOOK_MAX_BYTES:
        raise PayloadTooLargeError()
    try:
        report = provider.read_webhook(body, headers)
    except providers.WebhookSignatureError:
        raise InvalidSignatureError() from None
    except providers.WebhookUnreadableError:
        raise UnreadableNotificationError() from None
    match = _MERCHANT_REFERENCE.fullmatch(report.merchant_reference)
    order = selectors.order_by_id(int(match[1]), operator=operator) if match else None
    if order is None:
        raise OrderNotFoundError()
    if report.state == providers.PaymentState.PAID:
        _apply_success(provider, order, report)
    elif report.state == providers.PaymentState.FAILED:
        _apply_failure(provider, order)


def _apply_failure(provider: providers.PaymentProvider, order: PaymentOrder) -> None:
    """Sans effet sur une commande close ; confirmé par interrogation quand c'est possible."""
    if order.status not in PaymentOrder.OPEN_STATES:
        return
    if (
        provider.can_query(order.initiation_reference)
        and _query(provider, order).state != providers.PaymentState.FAILED
    ):
        raise PaymentUnconfirmedError()
    _record_failure(order.pk)


def _source_allowed(source_ip: str, networks: tuple[str, ...]) -> bool:
    if not networks:
        return True
    try:
        address = ipaddress.ip_address(source_ip)
        return any(address in ipaddress.ip_network(n, strict=False) for n in networks)
    except ValueError:  # adresse ou réseau illisible : refus
        return False


def _apply_success(
    provider: providers.PaymentProvider, order: PaymentOrder, report: providers.PaymentReport
) -> None:
    """Notification signée « payé » : montant et devise contrôlés, puis confirmation par
    interrogation quand elle est possible et que la commande n'est pas déjà payée."""
    if report.currency != CURRENCY:
        _refuse_currency(order, report)
    if report.amount is None:
        _refuse_unusable(order, report.transaction_reference)
    amount = report.amount
    # Montant ou référence inexploitables, ou commande déjà payée : rien à demander.
    if (
        amount == order.amount
        and is_reference(report.transaction_reference)
        and order.status not in _PAID_STATES
        and provider.can_query(order.initiation_reference)
    ):
        amount = _confirmed_amount(provider, order, report)
    mark_paid(order.pk, amount=amount, provider_reference=report.transaction_reference)


def _confirmed_amount(
    provider: providers.PaymentProvider, order: PaymentOrder, report: providers.PaymentReport
) -> int:
    confirmed = _query(provider, order)
    if confirmed.state != providers.PaymentState.PAID or (
        confirmed.transaction_reference
        and confirmed.transaction_reference != report.transaction_reference
    ):
        raise PaymentUnconfirmedError()
    if confirmed.currency not in ("", CURRENCY):
        _refuse_currency(order, confirmed)
    return order.amount if confirmed.amount is None else confirmed.amount


def _query(provider: providers.PaymentProvider, order: PaymentOrder) -> providers.PaymentReport:
    try:
        return provider.query_status(
            merchant_reference=merchant_reference(order),
            amount=order.amount,
            initiation_reference=order.initiation_reference,
        )
    except providers.ProviderError:
        raise PaymentUnconfirmedError() from None


def _refuse_currency(order: PaymentOrder, report: providers.PaymentReport) -> NoReturn:
    kind = PaymentAnomaly.Kind.CURRENCY_MISMATCH
    reference = report.transaction_reference
    amount = report.amount or 0
    record_anomaly(
        order,
        kind,
        reference if is_reference(reference) else "",
        amount if 0 <= amount <= _MAX_AMOUNT else 0,
    )
    _alert_anomaly(order.pk, kind)
    raise CurrencyMismatchError()


def _refuse_unusable(order: PaymentOrder, reference: str) -> NoReturn:
    """Confirmation sans montant exploitable."""
    kind = PaymentAnomaly.Kind.UNUSABLE_CONFIRMATION
    record_anomaly(order, kind, reference if is_reference(reference) else "", 0)
    _alert_anomaly(order.pk, kind)
    raise UnusableConfirmationError()


def _record_failure(order_id: int) -> None:
    with suppress(InvalidOrderTransitionError):  # payée entre-temps
        mark_failed(order_id)


def refresh_order_status(order_id: int) -> PaymentOrder:
    """Interroge l'opérateur et applique sa réponse (BE-049). Sans appel si la commande est déjà
    payée ou si rien ne permet d'interroger. Rejouable."""
    order = selectors.order_by_id(order_id)
    if order is None:
        raise OrderNotFoundError()
    if order.status in _PAID_STATES:
        return order
    provider = providers.get_provider(order.operator)
    if provider is None:
        raise OperatorUnavailableError()
    if not provider.can_query(order.initiation_reference):
        return order
    report = _query(provider, order)
    if report.state == providers.PaymentState.PAID:
        if report.currency not in ("", CURRENCY):
            _refuse_currency(order, report)
        # Montant non renvoyé : l'interrogation portait sur celui de la commande.
        amount = order.amount if report.amount is None else report.amount
        return mark_paid(order.pk, amount=amount, provider_reference=report.transaction_reference)
    if report.state == providers.PaymentState.FAILED and order.status == _Status.PENDING:
        _record_failure(order.pk)
        order.refresh_from_db()
    return order
