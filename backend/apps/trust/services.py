"""Logique métier des transactions : scan du QR (BE-032), code SMS et contestation (BE-033).

Ordre des verrous, partout : compte client, transaction, puis contestation (et, pour les avis,
vitrine puis avis). La suppression d'un compte suit le même.
"""

import hmac
import json
import logging
import re
import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from urllib.parse import urlsplit

import redis
from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q, QuerySet
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from apps.accounts.models import User
from apps.accounts.phone import PhoneNumberError, normalize_phone
from apps.core import parameters
from apps.core.crypto import DecryptionError, TokenExpiredError, blind_index, decrypt, encrypt
from apps.core.exceptions import DomainError, RateLimitedError
from apps.core.outbox import publish_event
from apps.core.public_text import clean_public_paragraphs
from apps.core.rate_limit import hit
from apps.core.redis_client import get_redis
from apps.core.sms import sms_is_configured
from apps.core.sms_service import send_sms
from apps.shops import services as shop_services

from . import report_services, review_services, visit_phones
from .errors import (
    AccountUnavailableError,
    DailyTransactionExistsError,
    DisputeExistsError,
    DisputeWindowClosedError,
    InvalidCodeError,
    InvalidPhoneError,
    InvalidTransactionTransitionError,
    ModerationForbiddenError,
    NotDisputableError,
    NotShopOwnerError,
    OwnShopError,
    ShopNotActiveError,
    SmsUnavailableError,
    TransactionExpiredError,
    TransactionNotFoundError,
)
from .models import CONAKRY, Dispute, Transaction
from .sms_codes import code_hash, generate_code, sms_text

logger = logging.getLogger(__name__)

EVENT_VERSION = 1
CODE_TTL = timedelta(hours=24)  # celle de la transaction en attente ; reprise dans le SMS
CODE_MAX_ATTEMPTS = 3
REASON_MAX_LENGTH = 500
_QR_PATH = re.compile(r"/q/([^/]+)/?\Z")
# Une prestation acquise : elle compte dans l'historique du client.
_SETTLED = (Transaction.Status.CONFIRMED, Transaction.Status.CANCELLED)


def read_qr_token(scanned: str) -> str:
    """Jeton seul, ou dernier segment d'une URL scannée `…/q/<jeton>/` ; vide si illisible.

    L'URL n'est jamais suivie et son hôte est ignoré : seule la signature du jeton fait foi.
    """
    if "/" not in scanned:
        return scanned
    try:
        path = urlsplit(scanned).path
    except ValueError:
        return ""
    found = _QR_PATH.search(path)
    return found[1] if found else ""


def conakry_day() -> date:
    return timezone.localdate(timezone=CONAKRY)


# ------------------------------------------------------------------------------- scan du QR
def confirm_by_qr(client: User, scanned: str) -> Transaction:
    """Confirme la prestation du jour à partir du QR scanné par le client.

    Jeton refusé : `invalid_qr_token` (levée par `shops`). Un code SMS en attente pour ce client
    dans cette boutique devient sans objet : il est expiré.
    """
    _enforce_creation_quota(client)
    shop = shop_services.verify_qr_token(read_qr_token(scanned))
    if shop.owner_id == client.pk:
        raise OwnShopError()
    with transaction.atomic():
        _lock_live_account(client)
        _expire(Transaction.objects.filter(shop_id=shop.pk, client_phone_hash=client.phone_hash))
        created = _insert_confirmed(client, shop.pk, Transaction.Method.QR)
        _publish("transaction.confirmed", created)
    return created


def _enforce_creation_quota(client: User) -> None:
    """Quota par compte, refus compris. Ouvert si Redis tombe : la contrainte en base reste."""
    try:
        result = hit(
            f"trust:create:quota:user:{client.pk}",
            limit=int(settings.TRANSACTION_CREATE_LIMIT),
            window_seconds=int(settings.TRANSACTION_CREATE_WINDOW_SECONDS),
        )
    except redis.RedisError:
        logger.error("transaction_quota_unavailable")
        return
    if not result.allowed:
        raise RateLimitedError(retry_after=result.retry_after)


def _lock_live_account(client: User) -> None:
    """Attend une suppression de compte en cours : aucune prestation après elle."""
    live = User.objects.select_for_update().filter(
        pk=client.pk, is_active=True, anonymized_at__isnull=True
    )
    if live.first() is None:
        raise AccountUnavailableError()


def _insert_confirmed(client: User, shop_id: int, method: str) -> Transaction:
    """Les contraintes uniques en base arbitrent les doublons, y compris concurrents."""
    day = conakry_day()
    try:
        with transaction.atomic():
            created = Transaction.objects.create(
                client=client,
                shop_id=shop_id,
                method=method,
                day=day,
                client_phone_hash=client.phone_hash,
            )
            created.transition_to(Transaction.Status.CONFIRMED)
            return created
    except IntegrityError:
        same_person = Q(client=client) | Q(client_phone_hash=client.phone_hash)
        occupied = Transaction.objects.filter(same_person, shop_id=shop_id, day=day)
        if occupied.exclude(status=Transaction.Status.EXPIRED).exists():
            raise DailyTransactionExistsError() from None
        raise


# ---------------------------------------------------------------- code SMS : saisie du numéro
@sensitive_variables("raw_phone", "phone", "code")
def initiate_by_sms(actor: User, shop_id: int, raw_phone: str) -> Transaction:
    """Le propriétaire saisit le numéro : transaction en attente et code envoyé par SMS.

    Aucune lecture de compte : la réponse, les écritures et la durée sont les mêmes que le numéro
    ait un compte ou non. Le rattachement n'a lieu qu'à la confirmation. Ressaisir le numéro
    renvoie un nouveau code sur la même transaction.
    """
    _own_active_shop(actor, shop_id)
    if not sms_is_configured():
        raise SmsUnavailableError()
    _enforce_sms_quota(f"shop:{shop_id}", settings.TRANSACTION_SMS_SHOP_LIMIT)
    try:
        phone = normalize_phone(raw_phone)
    except PhoneNumberError:
        raise InvalidPhoneError() from None
    phone_hash = blind_index(phone)
    if phone_hash == actor.phone_hash:
        raise OwnShopError()
    day = conakry_day()
    # Demandes SMS seules : un scan du client ne doit rien changer à la réponse.
    rows = Transaction.objects.filter(
        shop_id=shop_id, client_phone_hash=phone_hash, method=Transaction.Method.SMS
    )
    if rows.filter(day=day, status__in=_SETTLED).exists():
        raise DailyTransactionExistsError()
    _enforce_sms_quota(f"phone:{phone_hash}", settings.TRANSACTION_SMS_PHONE_LIMIT)
    _enforce_sms_quota("global", settings.TRANSACTION_SMS_GLOBAL_LIMIT)
    code = generate_code()
    subject = _open_pending(rows, shop_id, phone_hash, day, code)
    try:
        _enqueue_visit_code(subject.pk, phone, code)
    except Exception as exc:  # broker injoignable : jamais de détail journalisé
        logger.error("transaction_code_enqueue_failed", extra={"error_type": type(exc).__name__})
        with transaction.atomic():
            _expire(Transaction.objects.filter(pk=subject.pk))
        raise SmsUnavailableError() from None
    visit_phones.remember(subject.pk, phone)
    return subject


def _own_active_shop(actor: User, shop_id: int) -> None:
    shop = shop_services.shop_ref(shop_id)
    if shop is None:
        raise TransactionNotFoundError()
    active = shop.is_public
    if shop.owner_id != actor.pk:
        # Un tiers n'apprend rien d'une vitrine non publique.
        if not active:
            raise TransactionNotFoundError()
        raise NotShopOwnerError()
    if not active:
        raise ShopNotActiveError()


def _enforce_sms_quota(scope: str, limit: int) -> None:
    """Le SMS coûte et peut harceler : refus si Redis tombe (comme l'OTP)."""
    try:
        result = hit(
            f"trust:sms:quota:{scope}",
            limit=int(limit),
            window_seconds=int(settings.TRANSACTION_SMS_WINDOW_SECONDS),
        )
    except redis.RedisError:
        logger.error("transaction_sms_quota_unavailable")
        raise SmsUnavailableError() from None
    if not result.allowed:
        logger.warning("transaction_sms_quota_reached", extra={"scope": scope.split(":")[0]})
        raise RateLimitedError(retry_after=result.retry_after)


@sensitive_variables("code")
def _open_pending(
    rows: QuerySet[Transaction], shop_id: int, phone_hash: str, day: date, code: str
) -> Transaction:
    """Transaction en attente du numéro, créée ou reprise, portant le nouveau code."""
    for retry in (False, True):
        try:
            with transaction.atomic():
                _expire(rows.filter(expires_at__lte=timezone.now()))
                subject = rows.select_for_update().filter(status=Transaction.Status.PENDING).first()
                if subject is None:
                    subject = Transaction.objects.create(
                        shop_id=shop_id,
                        method=Transaction.Method.SMS,
                        day=day,
                        client_phone_hash=phone_hash,
                        expires_at=timezone.now() + CODE_TTL,
                    )
                subject.code_hash = code_hash(subject.pk, phone_hash, code)
                subject.code_attempts = 0
                subject.save(update_fields=["code_hash", "code_attempts"])
                return subject
        except IntegrityError:
            if retry:
                raise DailyTransactionExistsError() from None
    raise AssertionError("inaccessible")  # pragma: no cover


@sensitive_variables("phone", "code", "token")
def _enqueue_visit_code(transaction_id: int, phone: str, code: str) -> None:
    """Numéro et code ne voyagent que chiffrés, dans un message qui expire avec eux."""
    from . import tasks  # import différé : tasks importe ce module

    token = encrypt(json.dumps({"t": transaction_id, "p": phone, "c": code}))
    tasks.send_visit_code_sms.apply_async(
        args=[str(uuid.uuid4()), token],
        expires=int(CODE_TTL.total_seconds()),
        retry=True,
        retry_policy={
            "max_retries": 2,
            "interval_start": 0,
            "interval_step": 0.2,
            "interval_max": 0.5,
        },
    )


# ------------------------------------------------------------------------ code SMS : worker
@sensitive_variables("token", "data", "phone", "code")
def deliver_visit_code(delivery_id: str, token: str, *, redelivered: bool = False) -> str:
    """Envoie le SMS d'un message de la file. Idempotent, redélivrances bornées, et jamais un
    code remplacé, utilisé ou expiré. Lève l'erreur du fournisseur pour un nouvel essai."""
    try:
        uuid.UUID(delivery_id)
        data = json.loads(decrypt(token, ttl=int(CODE_TTL.total_seconds())))
        transaction_id, phone, code = int(data["t"]), str(data["p"]), str(data["c"])
    except TokenExpiredError:
        return "stale"
    except (ValueError, KeyError, TypeError, DecryptionError):
        return "invalid"
    client = get_redis()
    ttl = int(CODE_TTL.total_seconds())
    if client.exists(f"trust:sms:done:{delivery_id}"):
        return "duplicate"
    if redelivered:
        counter = f"trust:sms:redelivered:{delivery_id}"
        deliveries = int(client.incr(counter))
        client.expire(counter, ttl)
        if deliveries >= int(settings.OTP_SMS_MAX_ATTEMPTS):
            return "abandoned"
    subject = Transaction.objects.filter(
        pk=transaction_id, status=Transaction.Status.PENDING, expires_at__gt=timezone.now()
    ).first()
    expected = code_hash(transaction_id, blind_index(phone), code)
    if subject is None or not hmac.compare_digest(subject.code_hash, expected):
        return "stale"
    name = shop_services.shop_summaries([subject.shop_id])[subject.shop_id].name
    send_sms(phone, sms_text(code, name), purpose="transaction")
    client.set(f"trust:sms:done:{delivery_id}", 1, ex=ttl)
    return "sent"


@sensitive_variables("token", "data")
def abandon_visit_code(token: str, *, error_type: str) -> None:
    """Dernier essai raté : le code jamais reçu est invalidé (ressaisir le numéro en renvoie un)."""
    logger.error("transaction_code_sms_failed", extra={"error_type": error_type})
    try:
        data = json.loads(decrypt(token))
        transaction_id = int(data["t"])
        expected = code_hash(transaction_id, blind_index(str(data["p"])), str(data["c"]))
    except (ValueError, KeyError, TypeError, DecryptionError):
        return
    Transaction.objects.filter(pk=transaction_id, code_hash=expected).update(code_hash="")


# ----------------------------------------------------------------- code SMS : saisie du code
@sensitive_variables("code")
def confirm_by_code(actor: User, shop_id: int, transaction_id: int, code: str) -> Transaction:
    """Confirme avec le code dicté par le client, et rattache son compte s'il en a un.

    Les refus sont levés APRÈS la validation de la transaction de base : un essai compté ou une
    expiration constatée restent acquis.
    """
    _own_active_shop(actor, shop_id)
    phone_hash = (
        Transaction.objects.filter(pk=transaction_id, shop_id=shop_id)
        .values_list("client_phone_hash", flat=True)
        .first()
    )
    if phone_hash is None:
        raise TransactionNotFoundError()
    with transaction.atomic():
        account = None
        if phone_hash:
            account = (
                User.objects.select_for_update()
                .filter(phone_hash=phone_hash, anonymized_at__isnull=True)
                .first()
            )
        subject = Transaction.objects.select_for_update().get(pk=transaction_id)
        refusal = _check_code(subject, code) or _settle(subject, account)
    if subject.status == Transaction.Status.EXPIRED:  # aucun solde ne sera à envoyer
        visit_phones.forget([subject.pk])
    if refusal is not None:
        raise refusal
    return subject


@sensitive_variables("code", "expected")
def _check_code(subject: Transaction, code: str) -> DomainError | None:
    if (subject.method, subject.status) == (Transaction.Method.SMS, Transaction.Status.EXPIRED):
        return TransactionExpiredError()
    if subject.status != Transaction.Status.PENDING:
        return InvalidTransactionTransitionError(
            details={"from": str(subject.status), "to": str(Transaction.Status.CONFIRMED)}
        )
    if subject.expires_at is None or subject.expires_at <= timezone.now():
        subject.transition_to(Transaction.Status.EXPIRED)
        return TransactionExpiredError()
    if not subject.code_hash:  # épuisé ou jamais envoyé
        return InvalidCodeError(details={"attempts_left": 0})
    expected = code_hash(subject.pk, subject.client_phone_hash, code)
    if hmac.compare_digest(subject.code_hash, expected):
        return None
    subject.code_attempts += 1
    left = max(CODE_MAX_ATTEMPTS - subject.code_attempts, 0)
    if not left:
        subject.code_hash = ""
    subject.save(update_fields=["code_hash", "code_attempts"])
    return InvalidCodeError(details={"attempts_left": left})


def _settle(subject: Transaction, account: User | None) -> DomainError | None:
    """Code prouvé : confirmation, sauf si ce compte a déjà sa prestation du jour ici."""
    try:
        with transaction.atomic():
            subject.client = account
            subject.transition_to(Transaction.Status.CONFIRMED)
    except IntegrityError:
        subject.refresh_from_db()
        subject.transition_to(Transaction.Status.EXPIRED)
        return DailyTransactionExistsError()
    _publish("transaction.confirmed", subject)
    return None


# ------------------------------------------------- expiration, rattachement et effacement
def _expire(rows: QuerySet[Transaction]) -> None:
    """Expire les lignes en attente de la sélection ; à appeler dans une transaction."""
    pending = list(rows.filter(status=Transaction.Status.PENDING).select_for_update())
    for row in pending:
        row.transition_to(Transaction.Status.EXPIRED)
    visit_phones.forget([row.pk for row in pending])


def expire_transactions() -> int:
    """Tâche périodique, rejouable : expire les demandes échues par lots (les lignes verrouillées
    par une saisie en cours sont laissées) et oublie les empreintes devenues inutiles.
    Renvoie le nombre de demandes expirées."""
    now = timezone.now()
    size = int(settings.TRANSACTION_EXPIRY_BATCH_SIZE)
    expired = 0
    while True:
        with transaction.atomic():
            batch = list(
                Transaction.objects.select_for_update(skip_locked=True)
                .filter(status=Transaction.Status.PENDING, expires_at__lte=now)
                .order_by("expires_at")[:size]
            )
            for row in batch:
                row.transition_to(Transaction.Status.EXPIRED)
        visit_phones.forget([row.pk for row in batch])
        expired += len(batch)
        if len(batch) < size:
            break
    hashed = Transaction.objects.exclude(client_phone_hash="").filter(status__in=_SETTLED)
    # Compte rattaché : l'empreinte ne servait qu'à l'anti-doublon du jour.
    hashed.filter(client__isnull=False, day__lt=conakry_day()).update(client_phone_hash="")
    # Sans compte : gardée un temps limité, pour le rattachement.
    retention = timedelta(days=int(settings.TRANSACTION_PHONE_HASH_RETENTION_DAYS))
    hashed.filter(client__isnull=True, confirmed_at__lte=now - retention).update(
        client_phone_hash=""
    )
    return expired


def attach_client(user: User) -> int:
    """Rattache à un compte au numéro vérifié ses prestations confirmées sans compte.

    Rejouable. Une prestation qui doublerait un jour déjà pris reste anonyme.
    """
    if not user.is_phone_verified:
        return 0
    waiting = Transaction.objects.filter(
        client__isnull=True, client_phone_hash=user.phone_hash, status__in=_SETTLED
    )
    if not waiting.exists():
        return 0
    attached = 0
    with transaction.atomic():
        # Compte d'abord, comme partout : sans quoi la clé étrangère interbloque.
        if not User.objects.select_for_update().filter(pk=user.pk, is_active=True):
            return 0
        for row in waiting.select_for_update().order_by("pk"):
            try:
                with transaction.atomic():
                    row.client = user
                    row.save(update_fields=["client"])
            except IntegrityError:
                row.client = None
                row.client_phone_hash = ""
                row.save(update_fields=["client_phone_hash"])
                continue
            attached += 1
            if row.status == Transaction.Status.CONFIRMED:
                _publish("transaction.client_linked", row)
    return attached


def erase_client_data(user_id: int, phone_hash: str = "") -> None:
    """Suppression de compte : empreinte, demandes en attente et motifs de contestation."""
    match = Q(client_id=user_id)
    if phone_hash:
        match |= Q(client_phone_hash=phone_hash)
    with transaction.atomic():
        rows = Transaction.objects.filter(match)
        visit_phones.forget(list(rows.values_list("pk", flat=True)))
        _expire(rows)
        rows.exclude(client_phone_hash="").update(client_phone_hash="")
        Dispute.objects.filter(transaction__client_id=user_id).exclude(reason="").update(reason="")
        review_services.erase_account_texts(user_id)
        report_services.erase_reporter_texts(user_id)


# --------------------------------------------------------------------------- contestation
def clean_reason(reason: str) -> str:
    return clean_public_paragraphs(reason, REASON_MAX_LENGTH)


def open_dispute(client: User, transaction_id: int, reason: str) -> Dispute:
    """Le client conteste sa prestation confirmée, dans le délai en vigueur à sa confirmation
    (7 jours par défaut). Rien n'est annulé ici."""
    with transaction.atomic():
        _lock_live_account(client)
        subject = (
            Transaction.objects.select_for_update()
            .filter(pk=transaction_id, client_id=client.pk)
            .first()
        )
        if subject is None:
            raise TransactionNotFoundError()
        if Dispute.objects.filter(transaction=subject).exists():
            raise DisputeExistsError()
        if subject.status != Transaction.Status.CONFIRMED or subject.confirmed_at is None:
            raise NotDisputableError()
        window = parameters.schedule(parameters.DISPUTE_WINDOW).at(subject.confirmed_at)
        if timezone.now() > subject.confirmed_at + window:
            raise DisputeWindowClosedError(window.days)
        return Dispute.objects.create(transaction=subject, reason=clean_reason(reason))


def decide_dispute(dispute_id: int, *, accepted: bool, moderator: User) -> Dispute:
    """Décision de modération (BE-063). Acceptée : la transaction est annulée et
    `transaction.cancelled` publié, pour le retrait des points (BE-041) ; son avis est retiré
    dans la même transaction."""
    if not (moderator.is_active and moderator.is_staff):
        raise ModerationForbiddenError()
    with transaction.atomic():
        subject = Transaction.objects.select_for_update().filter(dispute__pk=dispute_id).first()
        if subject is None:
            raise TransactionNotFoundError()
        dispute = Dispute.objects.get(pk=dispute_id)  # protégée par le verrou ci-dessus
        target = Dispute.Status.ACCEPTED if accepted else Dispute.Status.REJECTED
        dispute.transition_to(target, moderator_id=moderator.pk)
        if accepted:
            subject.transition_to(Transaction.Status.CANCELLED)
            review_services.withdraw_review(subject)
            _publish("transaction.cancelled", subject)
    return dispute


# ------------------------------------------------------- service public pour les autres modules
def take_visit_phone(transaction_id: int) -> str | None:
    """Numéro saisi pour ce passage, effacé en le lisant (BE-043) ; None s'il n'est plus gardé, ou
    si l'empreinte du passage a été effacée (compte supprimé pendant une panne de Redis)."""
    phone = visit_phones.take(transaction_id)
    if phone is None:
        return None
    known = Transaction.objects.filter(pk=transaction_id, client_phone_hash=blind_index(phone))
    return phone if known.exists() else None


def forget_visit_phone(transaction_id: int) -> None:
    visit_phones.forget([transaction_id])


@dataclass(frozen=True)
class VisitRef:
    shop_id: int
    client_id: int | None
    phone_hash: str  # vide si le client a un compte et que le jour est passé
    confirmed: bool


def visit_ref(transaction_id: int, *, lock: bool = False) -> VisitRef | None:
    """État actuel d'une prestation. Avec `lock`, son annulation et son rattachement attendent la
    fin de la transaction de l'appelant, qui verrouille le compte du client AVANT."""
    rows = Transaction.objects.filter(pk=transaction_id)
    if lock:
        rows = rows.select_for_update(no_key=True)
    subject = rows.first()
    if subject is None:
        return None
    return VisitRef(
        shop_id=subject.shop_id,
        client_id=subject.client_id,
        phone_hash=subject.client_phone_hash,
        confirmed=subject.status == Transaction.Status.CONFIRMED,
    )


def _publish(event_type: str, subject: Transaction) -> None:
    """Identifiants seuls ; `client_id` est nul tant que le client n'a pas de compte."""
    publish_event(
        event_type,
        {
            "version": EVENT_VERSION,
            "transaction_id": subject.pk,
            "shop_id": subject.shop_id,
            "client_id": subject.client_id,
        },
    )
