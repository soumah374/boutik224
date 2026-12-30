"""Logique métier des paiements. Les vues et les adaptateurs n'écrivent que par ce module."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import logging
import re
import uuid
from collections.abc import Mapping
from contextlib import suppress
from datetime import datetime, timedelta
from time import monotonic
from typing import NoReturn

import redis
from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import F, Q
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from apps.accounts.models import User
from apps.accounts.phone import PhoneNumberError, normalize_phone
from apps.core.client_ip import ip_bucket
from apps.core.crypto import blind_index
from apps.core.exceptions import DomainError, RateLimitedError
from apps.core.notifications import services as notification_services
from apps.core.outbox import publish_event
from apps.core.rate_limit import hit
from apps.core.redis_client import get_redis
from apps.listings import boost_services, listing_services
from apps.referentials import selectors as referential_selectors

from . import metrics, providers, selectors
from .errors import (
    BoostZoneConflictError,
    CurrencyMismatchError,
    ForbiddenSourceError,
    IdempotencyConflictError,
    InvalidNotificationTokenError,
    InvalidOrderError,
    InvalidOrderTransitionError,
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
    PaymentStatusRefusedError,
    PaymentUnconfirmedError,
    PriceUnavailableError,
    RefundForbiddenError,
    RefundNotDueError,
    UnreadableNotificationError,
    UnusableConfirmationError,
)
from .models import BoostState, Operator, PaymentAnomaly, PaymentOrder, Product

logger = logging.getLogger(__name__)

EVENT_ORDER_PAID = "payment.order_paid"
EVENT_BOOST_ACTIVATED = "payment.boost_activated"
EVENT_BOOST_REFUND_DUE = "payment.boost_refund_due"
EVENT_VERSION = 1
CURRENCY = "GNF"
MERCHANT_PREFIX = "BTK-"
_MERCHANT_REFERENCE = re.compile(rf"{MERCHANT_PREFIX}([0-9]{{1,18}})")
WEBHOOK_MAX_BYTES = 16 * 1024
EXPIRY_BATCH_SIZE = 500
BOOST_BATCH_SIZE = 200
BOOST_SWEEP_MAX_SECONDS = 45  # sous la période de beat
MAX_ANOMALIES_PER_ORDER = 20  # et par nature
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
    running = boost_services.current_boost(listing_id)
    if running is not None and running.commune_id != zone.pk:
        raise BoostZoneConflictError(details={"commune": running.commune_code})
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


@sensitive_variables("payer_phone")
def _initiation_request(order: PaymentOrder, payer_phone: str) -> providers.InitiationRequest:
    """Tout vient du serveur et de la configuration, sauf le numéro du payeur, jamais conservé."""
    back = f"{settings.PAYMENT_RETURN_URL}?order={order.pk}"
    # Rappel sans jeton (MTN) : l'adresse contient notre référence aléatoire, inconnue des tiers.
    target = order.initiation_reference or merchant_reference(order)
    webhook = reverse("payment-webhook", args=[order.operator, target])
    return providers.InitiationRequest(
        merchant_reference=merchant_reference(order),
        amount=order.amount,
        currency=CURRENCY,
        return_url=back,
        cancel_url=f"{back}&cancelled=1",
        notification_url=f"{settings.PUBLIC_BASE_URL}{webhook}",
        reference=order.initiation_reference,
        payer_phone=payer_phone,
    )


@sensitive_variables("payer_phone")
def _refuse_payer(payer_phone: str) -> Exception | None:
    """Une demande dérange la personne sur son téléphone : numéro exigé, et limité par numéro,
    tous comptes confondus. Sans Redis, aucune demande n'est envoyée."""
    try:
        payer_phone = normalize_phone(payer_phone)
    except PhoneNumberError as exc:
        return InvalidOrderError(details={"payer_phone": exc.messages})
    try:
        result = hit(
            f"payments:payer:{blind_index(payer_phone)}",
            limit=int(settings.PAYMENT_PAYER_LIMIT),
            window_seconds=int(settings.PAYMENT_PAYER_WINDOW_SECONDS),
        )
    except redis.RedisError:
        logger.error("payment_payer_quota_unavailable")
        return OperatorUnavailableError()
    return None if result.allowed else RateLimitedError(retry_after=result.retry_after)


@sensitive_variables("payer_phone", "payer")
def pay_order(buyer_id: int, order_id: int, *, payer_phone: str = "") -> PaymentOrder:
    """Lance le paiement, une seule fois par commande, hors de toute transaction. La commande est
    mise en attente AVANT l'appel : un résultat inconnu reste interrogeable et jamais renvoyé."""
    order, provider, refusal = _claim_initiation(buyer_id, order_id, payer_phone)
    if refusal is not None:  # levée hors transaction : l'expiration reste enregistrée
        raise refusal
    if provider is None:  # déjà lancé : même page de paiement, ou demande déjà sur le téléphone
        return order
    payer = normalize_phone(payer_phone) if provider.needs_payer_phone else ""  # déjà contrôlé
    try:
        result = provider.initiate(_initiation_request(order, payer))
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
            order.pk,
            initiation_reference=result.reference,
            payment_url=result.payment_url,
            notification_token=result.notification_token,
        )
    except InvalidOrderTransitionError:  # échec constaté avant la réponse d'initiation
        raise OrderNotPayableError() from None


@sensitive_variables("payer_phone")
def _claim_initiation(
    buyer_id: int, order_id: int, payer_phone: str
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
            started = order.payment_url or order.initiated_at
            unknown = None if started else PaymentInitiationUnknownError()
            return order, None, unknown
        if order.status != _Status.CREATED:
            return order, None, OrderNotPayableError()
        provider = providers.get_provider(order.operator)
        if provider is None:
            return order, None, OperatorUnavailableError()
        refusal = _refuse_payer(payer_phone) if provider.needs_payer_phone else None
        if refusal is not None:
            return order, None, refusal
        order.transition_to(_Status.PENDING)
        reference = provider.new_initiation_reference()
        if reference:  # enregistrée avant l'appel : un résultat inconnu reste interrogeable
            _store_initiation(order, reference, "", "")
    return order, provider, None


# ------------------------------------------------------------- boost (BE-048)
def activation_deadline(order: PaymentOrder) -> datetime:
    """Au-delà, un boost qui n'a pas pu démarrer est à rembourser."""
    assert order.paid_at is not None  # noqa: S101 - contrainte paymentorder_paid_has_receipt
    window = timedelta(days=int(settings.PAYMENT_BOOST_ACTIVATION_DAYS))
    return order.activation_deadline or order.paid_at + window


def boost_state(order: PaymentOrder) -> str | None:
    """Où en est le service d'une commande payée, tel que l'acheteur le lit ; nul avant."""
    if order.status == _Status.PAID:
        return BoostState.WAITING if order.refund_due_at is None else BoostState.TO_REFUND
    states: dict[str, str] = {
        _Status.SERVICE_ACTIVATED: BoostState.ACTIVE,
        _Status.COMPLETED: BoostState.COMPLETED,
        _Status.REFUNDED: BoostState.REFUNDED,
    }
    return states.get(order.status)


@transaction.atomic
def activate_boost(order_id: int) -> None:
    """Applique le boost d'une commande payée, une seule fois : la commande et l'annonce changent
    dans la même transaction, sous le verrou de la commande (puis de l'annonce). Sans effet dans
    tout autre état (événement rejoué) ; annonce non boostable : la commande reste payée, jusqu'à
    son échéance, puis à rembourser à la main."""
    order = _lock(order_id)
    if order.status != _Status.PAID or order.product != Product.LISTING_BOOST:
        return
    if order.refund_due_at is not None:
        return
    assert order.target_id is not None and order.commune_id is not None  # noqa: S101 - contrainte
    deadline = activation_deadline(order)
    attempt = boost_services.start_boost(
        order.target_id,
        commune_id=order.commune_id,
        duration=timedelta(days=order.duration_days),
        not_after=deadline,
    )
    if attempt.result == boost_services.BoostResult.STARTED:
        order.transition_to(_Status.SERVICE_ACTIVATED)
        publish_event(EVENT_BOOST_ACTIVATED, {"version": EVENT_VERSION, "order_id": order.pk})
    elif attempt.result == boost_services.BoostResult.OTHER_ZONE:
        _postpone_deadline(order, deadline, attempt.ends_at)
    elif attempt.result != boost_services.BoostResult.UNAVAILABLE:
        order.refund_due_at = timezone.now()
        order.save(update_fields=["refund_due_at"])
        publish_event(EVENT_BOOST_REFUND_DUE, {"version": EVENT_VERSION, "order_id": order.pk})
        logger.warning("payment_boost_refund_due order=%s", order.pk)


def _postpone_deadline(order: PaymentOrder, deadline: datetime, blocked_until: datetime | None) -> None:
    """L'attente d'un boost d'une autre commune ne condamne pas la commande : l'échéance repart
    de la fin de ce boost."""
    assert blocked_until is not None  # noqa: S101 - toujours fournie pour OTHER_ZONE
    later = blocked_until + timedelta(days=int(settings.PAYMENT_BOOST_ACTIVATION_DAYS))
    if later > deadline:
        order.activation_deadline = later
        order.save(update_fields=["activation_deadline"])


def mark_refunded(actor: User, order_id: int) -> PaymentOrder:
    """Constate un remboursement fait à la main chez l'opérateur (aucun appel ici), pour une
    commande de la liste « à rembourser ». Administrateurs seuls ; rejouable."""
    if not (actor.is_active and (actor.is_superuser or actor.role == User.Role.ADMIN)):
        raise RefundForbiddenError()
    with transaction.atomic():
        order = _lock(order_id)
        if order.status == _Status.REFUNDED:
            return order
        if order.status != _Status.PAID or order.refund_due_at is None:
            raise RefundNotDueError()
        order.transition_to(_Status.REFUNDED)
    logger.info("payment_order_refunded order=%s by=%s", order.pk, actor.pk)
    return order


def notify_buyer(order_id: int, template: str) -> None:
    """Une notification par commande et par modèle, sans donnée personnelle ni montant."""
    order = selectors.order_by_id(order_id)
    if order is not None:
        notification_services.notify(order.buyer_id, template, {}, f"{template}:{order.pk}")


def process_boosts() -> None:
    """Passage périodique : termine les commandes dont le boost est fini, et reprend les commandes
    payées en attente. Une commande par transaction, les plus anciennement vues d'abord."""
    now = timezone.now()
    due = PaymentOrder.objects.filter(
        Q(boost_checked_at__isnull=True) | Q(boost_checked_at__lt=now),
        product=Product.LISTING_BOOST,
        status__in=(_Status.PAID, _Status.SERVICE_ACTIVATED),
        refund_due_at__isnull=True,
    ).order_by(F("boost_checked_at").asc(nulls_first=True), "pk")
    deadline = monotonic() + BOOST_SWEEP_MAX_SECONDS
    while monotonic() < deadline:
        ids = list(due.values_list("pk", flat=True)[:BOOST_BATCH_SIZE])
        for order_id in ids:
            _process_boost(order_id)
        if len(ids) < BOOST_BATCH_SIZE:
            return


def _process_boost(order_id: int) -> None:
    try:
        with transaction.atomic():
            activate_boost(order_id)
            _complete_boost(order_id)
    except Exception as error:
        # Identifiant et type seuls ; la commande est notée vue : elle ne bloque pas les autres.
        logger.error("payment_boost_failed order=%s error=%s", order_id, type(error).__name__)
    PaymentOrder.objects.filter(pk=order_id).update(boost_checked_at=timezone.now())


def _complete_boost(order_id: int) -> None:
    order = _lock(order_id)
    if order.status != _Status.SERVICE_ACTIVATED:
        return
    assert order.target_id is not None and order.commune_id is not None  # noqa: S101 - contrainte
    running = boost_services.current_boost(order.target_id)
    if running is None or running.commune_id != order.commune_id:
        order.transition_to(_Status.COMPLETED)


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


def _fingerprint(value: str) -> str:
    """SHA-256 : les valeurs de l'opérateur sont longues et aléatoires, pas de clé à gérer."""
    return hashlib.sha256(value.encode("utf-8", "surrogatepass")).hexdigest() if value else ""


def _reference_taken(order: PaymentOrder, reference: str) -> bool:
    others = PaymentOrder.objects.exclude(pk=order.pk).filter(operator=order.operator)
    return others.filter(
        Q(provider_reference=reference) | Q(initiation_fingerprint=_fingerprint(reference))
    ).exists()


def mark_pending(
    order_id: int,
    *,
    initiation_reference: str = "",
    payment_url: str = "",
    notification_token: str = "",
) -> PaymentOrder:
    """Paiement lancé chez l'opérateur. Ses références sont enregistrées même arrivées tard
    (commande déjà en attente, payée ou expirée) ; elles ne changent jamais ensuite."""
    given = (initiation_reference, payment_url, notification_token)
    try:
        order, refusal = _record_initiation(order_id, *given)
    except IntegrityError:  # référence prise entre-temps : visible au second passage
        order, refusal = _record_initiation(order_id, *given)
    if refusal is not None:  # levée hors transaction : l'expiration et les références restent
        raise refusal
    return order


def _record_initiation(
    order_id: int, reference: str, payment_url: str, token: str
) -> tuple[PaymentOrder, Exception | None]:
    with transaction.atomic(durable=True):
        order = _lock(order_id)
        _store_initiation(order, reference, payment_url, token)
        if order.initiated_at is None:
            order.initiated_at = timezone.now()
            order.save(update_fields=["initiated_at"])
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


def _store_initiation(order: PaymentOrder, reference: str, payment_url: str, token: str) -> None:
    """Sur une commande close (payée, échouée), seules les empreintes sont gardées."""
    closed = order.status in _PAID_STATES or order.status == _Status.FAILED
    fields = ["initiation_fingerprint", "notification_fingerprint"]
    if reference:
        known = order.initiation_fingerprint
        if known not in ("", _fingerprint(reference)) or _reference_taken(order, reference):
            raise PaymentReferenceConflictError()
        order.initiation_fingerprint = _fingerprint(reference)
    if token:
        digest = _fingerprint(token)
        others = PaymentOrder.objects.exclude(pk=order.pk).filter(operator=order.operator)
        if order.notification_fingerprint not in ("", digest) or (
            others.filter(notification_fingerprint=digest).exists()
        ):
            raise PaymentReferenceConflictError()
        order.notification_fingerprint = digest
    if reference and not closed:
        order.initiation_reference = reference
        fields.append("initiation_reference")
    if payment_url and not closed:
        order.payment_url = payment_url
        fields.append("payment_url")
    order.save(update_fields=fields)


def _paid_anomaly(order: PaymentOrder, amount: int, reference: str) -> str | None:
    if amount != order.amount:
        return PaymentAnomaly.Kind.AMOUNT_MISMATCH
    if order.status in _PAID_STATES:
        same = (
            reference == order.provider_reference
            or _fingerprint(reference) == order.initiation_fingerprint
        )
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
    """Nombre borné par commande et par nature : qui connaît l'adresse de rappel ne remplit pas la
    table, et de faux montants ne cachent pas un second débit."""
    if order.anomalies.filter(kind=kind).count() >= MAX_ANOMALIES_PER_ORDER:
        return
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
def handle_webhook(
    operator: str, reference: str, body: bytes, headers: Mapping[str, str], source_ip: str
) -> None:
    """Notification d'un opérateur : un SIGNAL, jamais une preuve de paiement. Rejouable ; tout
    refus est compté et journalisé (sans le contenu reçu)."""
    if operator not in Operator.values:  # jamais une étiquette de métrique venue de l'URL
        raise OrderNotFoundError()
    if _too_many_refusals(operator, source_ip):  # ni lecture, ni requête, ni log : compté seulement
        metrics.WEBHOOKS.labels(operator=operator, outcome="refusal_limit").inc()
        raise RateLimitedError(retry_after=int(settings.PAYMENT_WEBHOOK_WINDOW_SECONDS))
    try:
        _process_notification(operator, reference, body, headers, source_ip)
    except DomainError as exc:
        metrics.WEBHOOKS.labels(operator=operator, outcome=exc.code).inc()
        logger.warning("payment_webhook_refused operator=%s reason=%s", operator, exc.code)
        if isinstance(exc, _UNAUTHENTICATED):
            _count_refusal(operator, source_ip)
        raise
    metrics.WEBHOOKS.labels(operator=operator, outcome="accepted").inc()


# Refus prononcés avant toute authentification : une notification authentique, même incohérente,
# n'entame jamais la limite.
_UNAUTHENTICATED = (
    InvalidNotificationTokenError,
    UnreadableNotificationError,
    ForbiddenSourceError,
    PayloadTooLargeError,
    OperatorUnavailableError,
)


def _refusals_key(operator: str, source_ip: str) -> str:
    return f"payments:webhook:refused:{operator}:{ip_bucket(source_ip)}"


def _too_many_refusals(operator: str, source_ip: str) -> bool:
    """Ouvert si Redis tombe : une vraie notification ne doit pas être perdue."""
    try:
        count = int(get_redis().get(_refusals_key(operator, source_ip)) or 0)
    except redis.RedisError:
        return False
    return count >= int(settings.PAYMENT_WEBHOOK_REFUSAL_LIMIT)


def _count_refusal(operator: str, source_ip: str) -> None:
    with suppress(redis.RedisError):
        hit(
            _refusals_key(operator, source_ip),
            limit=int(settings.PAYMENT_WEBHOOK_REFUSAL_LIMIT),
            window_seconds=int(settings.PAYMENT_WEBHOOK_WINDOW_SECONDS),
        )


def _process_notification(
    operator: str, reference: str, body: bytes, headers: Mapping[str, str], source_ip: str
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
    except providers.WebhookUnreadableError:
        raise UnreadableNotificationError() from None
    order = _notified_order(provider, reference, report)
    _check_announced_payment(order, report)
    if order.status in _PAID_STATES:
        _signal_on_paid_order(order, report)
    elif report.state != providers.PaymentState.PENDING:  # statut inconnu : l'opérateur tranche
        _keep_unverifiable_success(order, report)
        _verify_signal(order, report.state, source_ip)


def _keep_unverifiable_success(order: PaymentOrder, report: providers.PaymentReport) -> None:
    """Succès annoncé par une notification authentifiée, alors que la référence d'interrogation a
    été effacée (échec confirmé) : rien n'est payé, mais le rapprochement doit le voir."""
    erased = order.initiation_fingerprint and not order.initiation_reference
    if erased and report.state == providers.PaymentState.PAID:
        kind = PaymentAnomaly.Kind.UNUSABLE_CONFIRMATION
        _record_refusal(order, kind, report.transaction_reference, report.amount or order.amount)


def _notified_order(
    provider: providers.PaymentProvider, reference: str, report: providers.PaymentReport
) -> PaymentOrder:
    """La commande désignée par l'URL de notification, jeton vérifié en temps constant. Sans
    jeton, l'URL porte notre référence aléatoire : la connaître tient lieu d'authentification."""
    if not provider.uses_notification_token:
        order = selectors.order_by_initiation(provider.operator, _fingerprint(reference))
        if order is None:
            raise InvalidNotificationTokenError()
        if report.merchant_reference not in ("", merchant_reference(order)):
            raise UnreadableNotificationError()
        return order
    match = _MERCHANT_REFERENCE.fullmatch(reference)
    order = selectors.order_by_id(int(match[1]), operator=provider.operator) if match else None
    stored = order.notification_fingerprint if order else ""
    received = _fingerprint(report.notification_token)
    if order is None or not hmac.compare_digest(received, stored) or not stored:
        raise InvalidNotificationTokenError()
    if report.merchant_reference not in ("", reference):
        raise UnreadableNotificationError()
    return order


def _check_announced_payment(order: PaymentOrder, report: providers.PaymentReport) -> None:
    """Montant et devise sont facultatifs dans une notification ; présents et faux : anomalie."""
    if report.currency not in ("", CURRENCY):
        _refuse_currency(order, report)
    if report.amount is not None and report.amount != order.amount:
        kind = PaymentAnomaly.Kind.AMOUNT_MISMATCH
        _record_refusal(order, kind, report.transaction_reference, report.amount)
        raise PaymentAmountMismatchError()


def _signal_on_paid_order(order: PaymentOrder, report: providers.PaymentReport) -> None:
    """Rien à vérifier ; seule la notification d'une AUTRE transaction est gardée."""
    reference = report.transaction_reference
    if report.state == providers.PaymentState.PAID and is_reference(reference):
        mark_paid(order.pk, amount=order.amount, provider_reference=reference)


def _verify_signal(order: PaymentOrder, announced: str, source_ip: str) -> None:
    """Interroge l'opérateur ; non concluant : rien ne change et la notification est refusée."""
    closed = order.status in (_Status.FAILED, _Status.EXPIRED)
    if announced != providers.PaymentState.PAID and closed and not order.initiation_reference:
        return  # échec déjà acté, jeton effacé : un doublon réussit de même
    if not order.initiation_reference:
        raise PaymentUnconfirmedError()
    _enforce_webhook_quota(order.pk, source_ip)
    status = refresh_order_status(order.pk).status
    unsettled = (
        status not in _PAID_STATES
        if announced == providers.PaymentState.PAID
        else status == _Status.PENDING
    )
    if unsettled:
        raise PaymentUnconfirmedError()


def _enforce_webhook_quota(order_id: int, source_ip: str) -> None:
    """Une notification ne doit pas permettre de marteler l'opérateur. Sans Redis, pas
    d'interrogation ici : BE-049 reprendra la commande."""
    window = int(settings.PAYMENT_WEBHOOK_WINDOW_SECONDS)
    quotas = (
        (f"ip:{ip_bucket(source_ip)}", int(settings.PAYMENT_WEBHOOK_IP_LIMIT)),
        (f"order:{order_id}", int(settings.PAYMENT_WEBHOOK_ORDER_LIMIT)),
    )
    for subject, limit in quotas:
        try:
            result = hit(f"payments:webhook:{subject}", limit=limit, window_seconds=window)
        except redis.RedisError:
            raise PaymentUnconfirmedError() from None
        if not result.allowed:
            raise RateLimitedError(retry_after=result.retry_after)


def _source_allowed(source_ip: str, networks: tuple[str, ...]) -> bool:
    if not networks:
        return True
    try:
        address = ipaddress.ip_address(source_ip)
        return any(address in ipaddress.ip_network(n, strict=False) for n in networks)
    except ValueError:  # adresse ou réseau illisible : refus
        return False


def _query(provider: providers.PaymentProvider, order: PaymentOrder) -> providers.PaymentReport:
    try:
        return provider.query_status(
            merchant_reference=merchant_reference(order),
            amount=order.amount,
            initiation_reference=order.initiation_reference,
        )
    except providers.ProviderOrderRefused:
        raise PaymentStatusRefusedError() from None
    except providers.ProviderError:
        raise PaymentUnconfirmedError() from None


def _record_refusal(order: PaymentOrder, kind: str, reference: str, amount: int) -> None:
    record_anomaly(
        order,
        kind,
        reference if is_reference(reference) else "",
        amount if 0 <= amount <= _MAX_AMOUNT else 0,
    )
    _alert_anomaly(order.pk, kind)


def _refuse_currency(order: PaymentOrder, report: providers.PaymentReport) -> NoReturn:
    kind = PaymentAnomaly.Kind.CURRENCY_MISMATCH
    _record_refusal(order, kind, report.transaction_reference, report.amount or 0)
    raise CurrencyMismatchError()


def refresh_order_status(order_id: int) -> PaymentOrder:
    """Interroge l'opérateur et applique sa réponse : SEULE voie d'un paiement venu de lui
    (webhook, BE-049). Sans appel si la commande est payée ou sans référence à présenter."""
    order = selectors.order_by_id(order_id)
    if order is None:
        raise OrderNotFoundError()
    if order.status in _PAID_STATES:
        return order
    provider = providers.get_provider(order.operator)
    if provider is None:
        raise OperatorUnavailableError()
    if not order.initiation_reference:
        return order
    report = _query(provider, order)
    if report.state == providers.PaymentState.PAID:
        if report.currency not in ("", CURRENCY):
            _refuse_currency(order, report)
        # Montant non renvoyé : l'interrogation portait sur celui de la commande.
        amount = order.amount if report.amount is None else report.amount
        return mark_paid(order.pk, amount=amount, provider_reference=report.transaction_reference)
    if report.state == providers.PaymentState.FAILED:
        _settle_failure(order.pk)
        order.refresh_from_db()
    return order


def _settle_failure(order_id: int) -> None:
    """Refus confirmé : la commande en attente échoue ; expirée, elle oublie son jeton."""
    with transaction.atomic():
        order = _lock(order_id)
        if order.status == _Status.PENDING:
            order.transition_to(_Status.FAILED)
        elif order.status == _Status.EXPIRED:
            order.initiation_reference = order.payment_url = ""
            order.save(update_fields=["initiation_reference", "payment_url"])
