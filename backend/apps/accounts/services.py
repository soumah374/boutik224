"""Services du module accounts."""

from __future__ import annotations

import calendar
import dataclasses
import hmac
import json
import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import cast

import redis
from celery import Task
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured, PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import QuerySet
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.client_ip import ip_bucket
from apps.core.crypto import DecryptionError, TokenExpiredError, blind_index, decrypt, encrypt
from apps.core.exceptions import RateLimitedError
from apps.core.log_filters import mask_free_text
from apps.core.mailer import email_is_enabled
from apps.core.notifications import services as notification_services
from apps.core.otp_dev_log import log_otp_code
from apps.core.outbox import publish_event
from apps.core.rate_limit import hit, refund
from apps.core.redis_client import get_redis
from apps.core.sms import sms_is_configured
from apps.core.sms_service import send_sms
from apps.listings import listing_services
from apps.loyalty import services as loyalty_services
from apps.shops import services as shop_services
from apps.trust import services as trust_services

from . import email_quota, metrics, otp, request_quota, tokens, verify_quota
from .code_delivery import CONFIRM, LINK
from .code_delivery import scope as code_scope
from .delivery import DeliveryOutcome, deliver_once
from .errors import (
    AccountDisabledError,
    AdminOtpBusyError,
    AdminOtpRefusedError,
    DeviceNotFoundError,
    EmailChannelDisabledError,
    InvalidOtpError,
    InvalidPhoneError,
    InvalidTokenError,
    OtpUnavailableError,
    VerificationUnavailableError,
)
from .models import (
    MAX_REFRESH_REUSE_GRACE_SECONDS,
    AdminOtpIssue,
    Device,
    EmailChange,
    User,
)
from .phone import PhoneNumberError, normalize_phone

logger = logging.getLogger(__name__)


def _validity_label(ttl_seconds: int) -> str:
    minutes = max(1, -(-ttl_seconds // 60))
    return f"{minutes} minute" + ("s" if minutes > 1 else "")


def otp_sms_text(code: str) -> str:
    return (
        f"Boutik224 : votre code de vérification est {code}. "
        f"Il expire dans {_validity_label(int(settings.OTP_TTL_SECONDS))}. "
        "Ne le partagez avec personne."
    )


def _enforce_quota(key: str, *, limit: int, window_seconds: int, scope: str) -> None:
    """Applique un quota ; un refus est signalé (métrique + log) pour l'exploitation.

    `scope` désigne le type de quota (étiquette de métrique) : ni numéro ni IP n'est journalisé.
    """
    result = hit(key, limit=limit, window_seconds=window_seconds)
    if not result.allowed:
        metrics.QUOTA_REACHED.labels(scope=scope).inc()
        logger.warning("quota_reached", extra={"scope": scope, "retry_after": result.retry_after})
        raise RateLimitedError(retry_after=result.retry_after)


def enforce_member_quota(key: str, *, limit: int, window_seconds: int, scope: str) -> None:
    """Quota d'une action de l'équipe. Ouvert si Redis est indisponible : l'action reste
    réservée à l'équipe et suspendre ne doit pas dépendre de Redis."""
    try:
        _enforce_quota(key, limit=limit, window_seconds=window_seconds, scope=scope)
    except redis.RedisError:
        logger.error("member_quota_unavailable")


def _enforce_number_quotas(phone_hash: str, address: str) -> None:
    """Applique les quotas du numéro. Un refus rend ce que les précédents avaient compté : une
    demande refusée à cause d'autrui n'entame ni le quota du titulaire ni celui du jour."""
    passed: list[request_quota.Quota] = []
    for quota in request_quota.number_quotas(phone_hash, address):
        try:
            _enforce_quota(
                quota.key,
                limit=quota.limit,
                window_seconds=quota.window_seconds,
                scope=quota.scope,
            )
        except RateLimitedError:
            for earlier in passed:
                refund(earlier.key, window_seconds=earlier.window_seconds)
            raise
        passed.append(quota)


def enforce_code_ip_quota(client_ip: str) -> None:
    """Quota par IP de toutes les demandes de code (connexion et confirmation)."""
    try:
        _enforce_quota(
            f"otp:quota:ip:{blind_index(ip_bucket(client_ip))}",
            limit=int(settings.OTP_IP_LIMIT),
            window_seconds=int(settings.OTP_IP_WINDOW_SECONDS),
            scope="otp_ip",
        )
    except redis.RedisError:
        logger.error("otp_redis_unavailable")
        raise OtpUnavailableError() from None


def enforce_number_quotas(phone_hash: str, client_ip: str) -> str:
    """Quotas d'envoi d'un numéro, partagés par tous les canaux ; rend l'empreinte de l'IP."""
    address = request_quota.address_hash(client_ip)
    _enforce_number_quotas(phone_hash, address)
    return address


def request_otp(raw_phone: str, client_ip: str, channel: str = "sms") -> str:
    """Génère un code OTP, en stocke le hash et le fait envoyer ; rend l'identifiant de demande.

    `channel` : `sms`, `email` ou `both` (BE-014-a, voir `email_login` : le compte n'est lu que
    par le worker). Un seul code et un seul quota quel que soit le canal.

    Cet identifiant (`challenge_id`) est exigé pour vérifier le code (BE-012-b). Chaque demande a
    son propre code : en redemander un n'annule pas les précédents.
    Identique que le numéro corresponde à un compte ou non (connexion comme inscription) : aucune
    lecture de la base. Ordre : quota IP (compte aussi les numéros invalides) -> validation ->
    fournisseur SMS déclaré (sinon `OtpUnavailableError`, sans rien écrire) ->
    quotas du numéro (`request_quota`) -> génération et stockage -> envoi. Lève `RateLimitedError`,
    `InvalidPhoneError` ou `OtpUnavailableError`. Code, numéro et identifiant ne sont jamais
    journalisés.
    """
    enforce_code_ip_quota(client_ip)
    try:
        try:
            phone = normalize_phone(raw_phone)
        except PhoneNumberError:
            raise InvalidPhoneError() from None
        if channel != "sms" and not email_is_enabled():
            raise EmailChannelDisabledError()  # état de la plateforme, le même pour tout numéro
        if channel == "sms" and not sms_is_configured():
            # Avant tout stockage : une demande vouée à l'échec ne doit ni remplacer un code
            # généré depuis l'admin ni consommer le quota du numéro.
            logger.warning("otp_sms_not_configured")
            raise OtpUnavailableError()
        phone_hash = blind_index(phone)
        address = enforce_number_quotas(phone_hash, client_ip)
        # Avant toute lecture du compte, et pour tout numéro (voir `email_quota`).
        mail_allowed = channel != "sms" and email_quota.admit_login(address)
        code = otp.generate_code()
        challenge_id = otp.new_challenge_id()
        otp.store_sms_code(phone_hash, challenge_id, code)
    except redis.RedisError:
        # Échec fermé : sans quotas fiables, on n'envoie pas de SMS (coût, abus).
        logger.error("otp_redis_unavailable")
        raise OtpUnavailableError() from None

    try:
        if channel == "sms":
            _enqueue_otp_sms(phone, code, challenge_id, address)
        else:
            from . import email_login  # import différé : email_login importe ce module

            email_login.publish_dispatch(
                email_login.LoginCode(phone, code, challenge_id, address, channel, mail_allowed)
            )
    except Exception as exc:
        report_enqueue_failure(exc)
        _discard_undelivered(phone_hash, challenge_id, address)
        raise OtpUnavailableError() from None
    return challenge_id


def publish_delivery(task: Task, token: str) -> None:
    """Publie un envoi, avec une attente bornée si le broker est lent.

    Le code ne transite jamais en clair par le broker : le message porte un jeton Fernet (dont le
    destinataire et le code) qui n'est lisible qu'avec `FIELD_ENCRYPTION_KEYS`, et expire avec le
    code (`OTP_TTL_SECONDS`). Échec de publication : l'appelant supprime le code et rend 503.
    """
    task.apply_async(
        args=[str(uuid.uuid4()), token],
        expires=int(settings.OTP_TTL_SECONDS),
        retry=True,
        retry_policy={
            "max_retries": 2,
            "interval_start": 0,
            "interval_step": 0.2,
            "interval_max": 0.5,
        },
    )


def report_enqueue_failure(exc: Exception) -> None:
    """Broker injoignable ou message refusé : jamais de détail journalisé."""
    logger.error("otp_enqueue_failed", extra={"error_type": type(exc).__name__})
    metrics.OTP_ENQUEUE_FAILED.inc()


def _enqueue_otp_sms(phone: str, code: str, challenge_id: str, address: str) -> None:
    from . import tasks  # import différé : tasks importe ce module

    token = encrypt(json.dumps({"p": phone, "c": code, "r": challenge_id, "a": address}))
    publish_delivery(tasks.send_otp_sms, token)


OtpSmsOutcome = DeliveryOutcome


def deliver_otp_sms(delivery_id: str, token: str, *, redelivered: bool = False) -> OtpSmsOutcome:
    """Envoie le SMS d'un message de la file (exécuté par le worker, voir `delivery`)."""
    try:
        uuid.UUID(delivery_id)
        data = json.loads(decrypt(token, ttl=int(settings.OTP_TTL_SECONDS)))
        phone, code, challenge_id = str(data["p"]), str(data["c"]), str(data["r"])
    except TokenExpiredError:
        return OtpSmsOutcome.STALE  # resté en file plus longtemps que le code : rien à envoyer
    except (ValueError, KeyError, TypeError, DecryptionError):
        return OtpSmsOutcome.INVALID

    def send() -> None:
        log_otp_code(phone, code)  # développement local uniquement
        send_sms(phone, otp_sms_text(code), purpose="otp")

    return deliver_once(
        delivery_id,
        redelivered=redelivered,
        is_pending=lambda: otp.is_pending(blind_index(phone), challenge_id),
        send=send,
    )


def abandon_otp_sms(token: str, *, error_type: str) -> None:
    """Dernier essai raté : le code inutilisable est supprimé, la demande rendue à la journée du
    numéro et l'échec signalé (sans secret)."""
    metrics.OTP_SMS_FAILED.inc()
    logger.error("otp_sms_failed", extra={"error_type": error_type})
    try:
        data = json.loads(decrypt(token))
        if data.get("k"):  # demande par e-mail ou les deux (voir `email_login`)
            return
        phone_hash, challenge_id = blind_index(str(data["p"])), str(data["r"])
        address = data.get("a")  # absent des messages de la version précédente
    except (ValueError, KeyError, TypeError, AttributeError, DecryptionError):
        logger.error("otp_discard_failed")
        return
    _discard_undelivered(phone_hash, challenge_id, None if address is None else str(address))


def discard_quietly(scope: str, challenge_id: str) -> None:
    try:
        otp.discard_sms_code(scope, challenge_id)
    except redis.RedisError:
        logger.error("otp_discard_failed")


def _discard_undelivered(phone_hash: str, challenge_id: str, address: str | None) -> None:
    """Supprime le code, puis rend la demande : jamais l'inverse (le code resterait à deviner)."""
    try:
        otp.discard_sms_code(phone_hash, challenge_id)
        if address is not None:
            request_quota.refund_day(phone_hash, address, challenge_id)
    except redis.RedisError:
        logger.error("otp_discard_failed")


@dataclass(frozen=True)
class LoginResult:
    tokens: tokens.IssuedTokens
    is_new_user: bool


def enforce_verify_quota(client_ip: str) -> None:
    """Quota anti-force-brute par IP de POST /auth/verify/ (compte aussi les requêtes invalides).

    La requête est comptée d'avance ; `login_with_otp` la rembourse si la connexion réussit.
    """
    try:
        _enforce_quota(
            verify_quota.ip_key(client_ip),
            limit=int(settings.VERIFY_IP_LIMIT),
            window_seconds=int(settings.VERIFY_IP_WINDOW_SECONDS),
            scope="verify_ip",
        )
    except redis.RedisError:
        logger.error("otp_redis_unavailable")
        raise VerificationUnavailableError() from None


def login_with_otp(
    client_ip: str,
    raw_phone: str,
    code: str,
    device_id: uuid.UUID,
    device_name: str = "",
    *,
    challenge_id: str | None = None,
) -> LoginResult:
    """`verify_otp` sous quotas, pour l'appelant qui a déjà passé `enforce_verify_quota`.

    Au-delà de `VERIFY_NUMBER_IP_LIMIT` échecs d'une IP sur un numéro, la demande est refusée
    (429) avant de lire le code : elle n'en consomme aucun essai, ni le quota de l'IP. Chaque
    parcours (SMS, code de l'équipe) a son compteur. Un identifiant de demande qui ne désigne
    aucun code en attente n'est compté que sur l'IP : un tiers derrière la même IP ne bloque pas
    le titulaire. Une connexion réussie ou une indisponibilité (503) rembourse les compteurs ;
    tout le reste (code faux, compte désactivé) reste compté.
    """
    try:
        phone_hash = blind_index(normalize_phone(raw_phone))
    except PhoneNumberError:
        raise InvalidPhoneError() from None
    ip_key = verify_quota.ip_key(client_ip)
    ip_window = int(settings.VERIFY_IP_WINDOW_SECONDS)
    window = int(settings.VERIFY_NUMBER_IP_WINDOW_SECONDS)
    if challenge_id is None:
        number_key = verify_quota.team_ip_key(phone_hash, client_ip)
        scope = "verify_team_ip"
    else:
        number_key = verify_quota.number_ip_key(phone_hash, client_ip)
        scope = "verify_number_ip"
    try:
        if challenge_id is not None and not otp.is_pending(phone_hash, challenge_id):
            raise InvalidOtpError()
        verify_quota.track(phone_hash, number_key, window_seconds=window)
        _enforce_quota(
            number_key,
            limit=int(settings.VERIFY_NUMBER_IP_LIMIT),
            window_seconds=window,
            scope=scope,
        )
    except RateLimitedError:
        _release_quietly(ip_key, ip_window)
        raise
    except redis.RedisError:
        logger.error("otp_redis_unavailable")
        _release_quietly(ip_key, ip_window)
        raise VerificationUnavailableError() from None
    try:
        result = verify_otp(
            raw_phone,
            code,
            device_id,
            device_name,
            challenge_id=challenge_id,
            client_ip=client_ip,
        )
    except VerificationUnavailableError:
        _release_quietly(number_key, window)
        _release_quietly(ip_key, ip_window)
        raise
    _release_quietly(number_key, window)
    _release_quietly(ip_key, ip_window)
    return result


def _release_quietly(key: str, window_seconds: int) -> None:
    """Une panne ici laisse l'essai compté, sans changer la réponse."""
    try:
        verify_quota.release(key, window_seconds=window_seconds)
    except redis.RedisError:
        logger.error("verify_quota_refund_failed")


def verify_otp(
    raw_phone: str,
    code: str,
    device_id: uuid.UUID,
    device_name: str = "",
    *,
    challenge_id: str | None = None,
    client_ip: str = "",
) -> LoginResult:
    """Vérifie un code, crée ou retrouve l'utilisateur et émet les jetons de l'appareil.

    Avec `challenge_id`, seul le code SMS de cette demande est essayé ; sans lui, seul le code
    donné par l'équipe l'est, au titre de `client_ip`. Toute cause d'échec (code faux, expiré,
    invalidé, jamais demandé, numéro inconnu, identifiant faux, code de l'autre sorte) lève la
    même `InvalidOtpError` : la base n'est lue qu'après la preuve du code. Le code est à usage
    unique et les essais sont comptés de façon atomique dans Redis.
    Un code de l'équipe n'ouvre jamais un compte du personnel, même devenu tel après la
    génération (même `InvalidOtpError`).
    """
    try:
        phone = normalize_phone(raw_phone)
    except PhoneNumberError:
        raise InvalidPhoneError() from None
    phone_hash = blind_index(phone)
    email_hash = None
    try:
        if challenge_id is None:
            matched = otp.consume_team_code(phone_hash, code, ip_bucket(client_ip))
        else:
            # Lu avant d'être consommé : un code envoyé par e-mail est lié à cette adresse.
            email_hash = otp.read(phone_hash, challenge_id, "email")
            matched = otp.consume_sms_code(phone_hash, challenge_id, code)
    except redis.RedisError:
        logger.error("otp_redis_unavailable")
        raise VerificationUnavailableError() from None
    if not matched:
        raise InvalidOtpError()
    with transaction.atomic():
        if email_hash is None:
            user, created = _get_or_create_user(phone)
            # Verrouillé puis relu : une suspension en cours passe avant l'appareil, ou le révoque.
            user = User.objects.select_for_update(no_key=True).get(pk=user.pk)
        else:
            user, created = _email_code_account(phone_hash, email_hash), False
        if challenge_id is None and is_staff_account(user):
            logger.warning("otp_admin_code_refused_staff", extra={"user_pk": user.pk})
            raise InvalidOtpError()
        if not user.is_active:
            raise AccountDisabledError()
        if user.phone_verified_at is None:
            user.mark_phone_verified()
        # Prestations confirmées par SMS avant la création du compte (BE-033).
        trust_services.attach_client(user)
        device = _register_device(user, device_id, device_name)
        issued = tokens.issue_tokens(user, device)
        device.start_session(issued.refresh_jti)  # l'ancien refresh de l'appareil est révoqué
    return LoginResult(tokens=issued, is_new_user=created)


def _email_code_account(phone_hash: str, email_hash: str) -> User:
    """Compte ouvert par un code reçu par e-mail (BE-014-a), verrouillé.

    Jamais de création : l'e-mail ne prouve pas un numéro. Le compte doit avoir gardé cette
    adresse et son numéro vérifié, et ne pas être devenu interne.
    """
    user = (
        User.objects.select_for_update(no_key=True)
        .filter(phone_hash=phone_hash, email_hash=email_hash, phone_verified_at__isnull=False)
        .first()
    )
    if user is None or is_staff_account(user):
        raise InvalidOtpError()
    return user


def _get_or_create_user(phone: str) -> tuple[User, bool]:
    phone_hash = blind_index(phone)
    try:
        return User.objects.get(phone_hash=phone_hash), False
    except User.DoesNotExist:
        pass
    try:
        with transaction.atomic():
            return User.objects.create_user(phone), True
    except IntegrityError:  # créé entre-temps par une requête concurrente : contrainte unique
        return User.objects.get(phone_hash=phone_hash), False
    except ValidationError as exc:
        if getattr(exc, "code", None) != "phone_taken":
            raise
        return User.objects.get(phone_hash=phone_hash), False


def _register_device(user: User, device_id: uuid.UUID, name: str) -> Device:
    device, _ = Device.objects.select_for_update().get_or_create(
        user=user, device_id=device_id, defaults={"name": name}
    )
    if name:
        device.name = name
    device.record_login(timezone.now())
    device.revoked_at = None
    device.save(update_fields=["name", "revoked_at", *Device.LOGIN_FIELDS])
    return device


# ------------------------------------------- code généré par le personnel (BE-014-b)
ADMIN_OTP_PERMISSION = "accounts.generate_admin_otp"
# Deux membres qui traitent la même personne : pendant ce délai, le second ne peut pas écraser le
# code que le premier est en train de transmettre.
ADMIN_OTP_RESERVATION_SECONDS = 60
AdminOtpTrace = Callable[[AdminOtpIssue.Outcome], None]


@dataclass(frozen=True)
class AdminIssuedOtp:
    """Code à transmettre à la personne : affiché une fois, jamais conservé."""

    code: str = dataclasses.field(repr=False)
    phone: str = dataclasses.field(repr=False)
    ttl_seconds: int
    replaced: bool = False  # un code admin encore en attente vient d'être annulé

    @property
    def validity(self) -> str:
        return _validity_label(self.ttl_seconds)


ADMIN_FORM_CLAIM_SECONDS = 3600


def claim_admin_form(submission_id: uuid.UUID) -> bool:
    """Vrai à la première soumission d'un formulaire de génération, faux ensuite.

    Empêche qu'un rechargement de la page (renvoi du POST) ou un double clic génère un nouveau
    code, qui annulerait celui déjà transmis. Redis indisponible : `OtpUnavailableError`.
    """
    try:
        key = f"otp:admin:form:{submission_id}"
        return hit(key, limit=1, window_seconds=ADMIN_FORM_CLAIM_SECONDS).allowed
    except redis.RedisError:
        logger.error("otp_redis_unavailable")
        raise OtpUnavailableError() from None


def can_issue_admin_otp(actor: User) -> bool:
    return actor.is_active and actor.is_staff and actor.has_perm(ADMIN_OTP_PERMISSION)


def is_staff_account(user: User) -> bool:
    return user.is_staff or user.is_superuser or user.role in User.STAFF_ROLES


def _admin_trace(actor: User, phone: str, account: User | None, reason: str) -> AdminOtpTrace:
    def trace(outcome: AdminOtpIssue.Outcome) -> None:
        AdminOtpIssue.objects.create(
            actor=actor,
            recipient_hash=blind_index(phone),
            recipient_hint=f"**{phone[-2:]}",
            account_id=account.pk if account else None,
            outcome=outcome,
            reason=reason,
        )

    return trace


def _enforce_admin_quota(actor: User, trace: AdminOtpTrace) -> None:
    try:
        _enforce_quota(
            f"otp:admin:quota:{actor.pk}",
            limit=int(settings.ADMIN_OTP_LIMIT),
            window_seconds=int(settings.ADMIN_OTP_WINDOW_SECONDS),
            scope="admin_otp",
        )
    except RateLimitedError:
        trace(AdminOtpIssue.Outcome.REFUSED_QUOTA)
        raise


def _refuse_ineligible_account(account: User | None, trace: AdminOtpTrace) -> None:
    """Comptes du personnel (prise de contrôle) et désactivés ; un numéro sans compte passe."""
    if account is None:
        return
    if is_staff_account(account):
        trace(AdminOtpIssue.Outcome.REFUSED_STAFF)
        raise AdminOtpRefusedError()
    if not account.is_active:
        trace(AdminOtpIssue.Outcome.REFUSED_DISABLED)
        raise AdminOtpRefusedError()


def _number_reservation_key(phone_hash: str) -> str:
    return f"otp:admin:number:{phone_hash}"


def _reserve_number(actor: User, phone_hash: str, trace: AdminOtpTrace) -> str | None:
    """Réserve le numéro au membre (`SET NX`, atomique) ; un autre membre est refusé.

    Renvoie le jeton de la réservation que CET appel vient de prendre (à libérer s'il échoue
    ensuite), ou None si le membre la détenait déjà : elle protège alors un code précédent.
    """
    client = get_redis()
    key = _number_reservation_key(phone_hash)
    token = f"{actor.pk}:{uuid.uuid4().hex}"
    if client.set(key, token, nx=True, ex=ADMIN_OTP_RESERVATION_SECONDS):
        return token
    if str(client.get(key)).startswith(f"{actor.pk}:"):
        client.set(key, token, ex=ADMIN_OTP_RESERVATION_SECONDS)
        return None
    trace(AdminOtpIssue.Outcome.REFUSED_BUSY)
    raise AdminOtpBusyError(retry_after=max(int(client.ttl(key)), 1))


def _release_number(phone_hash: str, token: str) -> None:
    """Libère la réservation si elle porte encore ce jeton (WATCH / MULTI) ; jamais une autre.

    Au mieux : un échec ici ne masque pas l'erreur d'origine, la réservation expire seule.
    """
    key = _number_reservation_key(phone_hash)
    try:
        with get_redis().pipeline() as pipe:
            pipe.watch(key)
            if pipe.get(key) != token:
                return
            pipe.multi()
            pipe.delete(key)
            pipe.execute()
    except redis.RedisError:
        logger.warning("admin_otp_release_failed")


@sensitive_variables("code")
def _store_admin_code(phone_hash: str, trace: AdminOtpTrace) -> tuple[str, bool]:
    """Trace puis stocke un nouveau code ; renvoie (code, un code admin a été remplacé)."""
    code = otp.generate_code()
    replaced = otp.has_team_code(phone_hash)
    # La trace est validée avant que le code ne soit rendu à l'appelant.
    with transaction.atomic():
        trace(AdminOtpIssue.Outcome.GENERATED)
        # La personne appelle souvent après s'être trompée : elle doit pouvoir saisir ce code.
        verify_quota.reset_number(phone_hash)
        otp.store_team_code(phone_hash, code)
    return code, replaced


@sensitive_variables("code")
def issue_admin_otp(actor: User, raw_phone: str, reason: str) -> AdminIssuedOtp:
    """Génère un code OTP sans SMS, pour qu'un membre du staff le transmette à la personne.

    Entrée distincte des codes SMS (BE-012-b) : il remplace le code d'équipe précédent, n'est pas
    annulé par une demande de SMS et se vérifie par `verify_otp` sans identifiant de demande.
    Quota propre à chaque membre ; les quotas du numéro ne sont ni lus ni modifiés.
    Toute tentative sur un numéro valide est tracée (`AdminOtpIssue`), refus compris. Lève
    `PermissionDenied`, `InvalidPhoneError`, `RateLimitedError`, `AdminOtpRefusedError`,
    `AdminOtpBusyError` ou `OtpUnavailableError`. `reason` vide : `ValueError`.
    """
    if not can_issue_admin_otp(actor):
        raise PermissionDenied
    reason = mask_free_text(reason.strip())[: AdminOtpIssue.REASON_MAX_LENGTH]
    if not reason:
        raise ValueError("Le motif est obligatoire.")
    try:
        phone = normalize_phone(raw_phone)
    except PhoneNumberError:
        raise InvalidPhoneError() from None
    phone_hash = blind_index(phone)
    account = User.objects.filter(phone_hash=phone_hash).first()
    trace = _admin_trace(actor, phone, account, reason)
    try:
        _enforce_admin_quota(actor, trace)
        _refuse_ineligible_account(account, trace)
        reservation = _reserve_number(actor, phone_hash, trace)
        try:
            code, replaced = _store_admin_code(phone_hash, trace)
        except Exception:
            if reservation:
                _release_number(phone_hash, reservation)
            raise
    except redis.RedisError:
        logger.error("otp_redis_unavailable")
        trace(AdminOtpIssue.Outcome.UNAVAILABLE)
        raise OtpUnavailableError() from None
    ttl = int(settings.OTP_TTL_SECONDS)
    return AdminIssuedOtp(code=code, phone=phone, ttl_seconds=ttl, replaced=replaced)


# ------------------------------------------------- conservation des traces (BE-014-b)
PURGE_BATCH_SIZE = 1000
MAX_RETENTION_MONTHS = 120  # dix ans


def check_admin_otp_configuration() -> None:
    """Conservation hors bornes : refusée au démarrage.

    Nulle ou négative, la purge effacerait tout le journal ; démesurée, le calcul de la date
    limite échouerait à chaque purge et rien ne serait jamais effacé.
    """
    if not 1 <= int(settings.ADMIN_OTP_TRACE_RETENTION_MONTHS) <= MAX_RETENTION_MONTHS:
        raise ImproperlyConfigured(
            "ADMIN_OTP_TRACE_RETENTION_MONTHS doit être compris entre 1 et "
            f"{MAX_RETENTION_MONTHS} (mois)."
        )


def _months_before(moment: datetime, months: int) -> datetime:
    """Même jour et même heure `months` mois civils plus tôt (ramené à la fin du mois)."""
    year, month_index = divmod(moment.year * 12 + moment.month - 1 - months, 12)
    month = month_index + 1
    day = min(moment.day, calendar.monthrange(year, month)[1])
    return moment.replace(year=year, month=month, day=day)


def purge_admin_otp_traces(batch_size: int = PURGE_BATCH_SIZE) -> int:
    """Supprime les traces strictement plus anciennes que la durée de conservation.

    Seule suppression permise (l'admin reste en lecture seule). Par lots, une transaction
    chacun ; rejouable sans effet. Renvoie et journalise le seul nombre de lignes supprimées.
    """
    check_admin_otp_configuration()
    cutoff = _months_before(timezone.now(), int(settings.ADMIN_OTP_TRACE_RETENTION_MONTHS))
    expired = AdminOtpIssue.objects.filter(created_at__lt=cutoff).order_by("pk")
    total = 0
    while batch := list(expired.values_list("pk", flat=True)[:batch_size]):
        total += AdminOtpIssue.objects.filter(pk__in=batch).delete()[0]
    logger.info("admin_otp_traces_purged", extra={"count": total})
    return total


# ------------------------------------------------------- rafraîchissement (BE-013)
def enforce_refresh_quota(client_ip: str) -> None:
    """Quota par IP de POST /auth/refresh/ (compte aussi les requêtes invalides).

    Échec OUVERT si Redis est indisponible : le quota n'est qu'un frein (la signature et la
    rotation protègent déjà les jetons), et une panne Redis ne doit pas déconnecter tout le monde.
    """
    try:
        _enforce_quota(
            f"auth:refresh:quota:ip:{blind_index(ip_bucket(client_ip))}",
            limit=int(settings.REFRESH_IP_LIMIT),
            window_seconds=int(settings.REFRESH_IP_WINDOW_SECONDS),
            scope="refresh_ip",
        )
    except redis.RedisError:
        logger.error("refresh_quota_unavailable")


def _int_claim(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        return int(value)  # type: ignore[call-overload]
    except (TypeError, ValueError):
        return None


def _decode_refresh(raw: str) -> tuple[int, int, str]:
    """Valide signature, expiration et type ; renvoie (utilisateur, appareil, jti) du jeton."""
    try:
        token = RefreshToken(raw)  # type: ignore[arg-type]
    except TokenError:
        raise InvalidTokenError() from None
    user_pk = _int_claim(token.get(api_settings.USER_ID_CLAIM))
    device_pk = _int_claim(token.get(tokens.DEVICE_CLAIM))
    jti = token.get("jti")
    if user_pk is None or device_pk is None or not isinstance(jti, str) or not jti:
        raise InvalidTokenError()
    return user_pk, device_pk, jti


def check_refresh_grace_configuration() -> None:
    """Délai de grâce hors bornes : refusé au démarrage (au-delà, un vol passerait trop bien)."""
    if not 0 <= int(settings.REFRESH_REUSE_GRACE_SECONDS) <= MAX_REFRESH_REUSE_GRACE_SECONDS:
        raise ImproperlyConfigured(
            "REFRESH_REUSE_GRACE_SECONDS doit être compris entre 0 et "
            f"{MAX_REFRESH_REUSE_GRACE_SECONDS} (secondes)."
        )


def refresh_session(raw_refresh: str) -> tokens.IssuedTokens:
    """Rotation du jeton de rafraîchissement avec détection de réutilisation.

    Famille = l'appareil (`Device`) : il porte le SEUL `jti` valide. Un jeton signé par nous dont
    le `jti` n'est pas le courant a donc forcément été émis puis remplacé. Si c'est le DERNIER
    remplacé et qu'il revient dans `REFRESH_REUSE_GRACE_SECONDS` (réponse perdue sur un réseau
    instable), le jeton courant est renvoyé sans nouvelle rotation. Sinon c'est une réutilisation
    et l'appareil est révoqué (le jeton légitime obtenu par rotation meurt aussi). Un jeton forgé,
    expiré ou mal typé échoue AVANT d'atteindre la base : il ne peut révoquer personne.
    La ligne de l'appareil est verrouillée (`SELECT ... FOR UPDATE`) : de deux rafraîchissements
    simultanés du même jeton, le second voit la rotation du premier (rejeu dans le délai).
    Toute cause d'échec lève la même `InvalidTokenError`.
    """
    user_pk, device_pk, jti = _decode_refresh(raw_refresh)
    grace = timedelta(seconds=int(settings.REFRESH_REUSE_GRACE_SECONDS))
    issued = None
    replayed = False
    with transaction.atomic():
        device = (
            Device.objects.select_for_update(of=("self",))
            .select_related("user")
            .filter(pk=device_pk, user_id=user_pk)
            .first()
        )
        if device is None or device.is_revoked:
            raise InvalidTokenError()
        now = timezone.now()  # après le verrou : jamais antérieur à la rotation concurrente
        current = hmac.compare_digest(jti, device.refresh_jti)
        replayed = not current and device.accepts_replay(jti, at=now, grace=grace)
        if not current and not replayed:
            _revoke_device(device)
        elif not device.user.is_active:
            raise InvalidTokenError()
        elif current:
            issued = tokens.issue_tokens(device.user, device, at=now)
            device.rotate_refresh(issued.refresh_jti, at=now)
        else:
            issued = _reissue_current_tokens(device, now)
    # hors du bloc atomique : la révocation est validée avant la réponse 401
    context = {"device_pk": device.pk, "user_pk": device.user_id}
    if issued is None:
        metrics.REFRESH_REUSE_DETECTED.inc()
        logger.warning("refresh_token_reuse_detected", extra=context)
        raise InvalidTokenError()
    if replayed:
        metrics.REFRESH_REPLAY_ACCEPTED.inc()
        logger.info("refresh_token_replay_accepted", extra=context)
    return issued


def _reissue_current_tokens(device: Device, now: datetime) -> tokens.IssuedTokens:
    """Rejeu accepté : même refresh courant, ni le délai ni l'expiration ne sont repoussés."""
    rotated_at = cast(datetime, device.refresh_rotated_at)  # garanti par `accepts_replay`
    issued = tokens.reissue_tokens(
        device.user, device, jti=device.refresh_jti, issued_at=rotated_at
    )
    device.last_seen_at = now
    device.save(update_fields=["last_seen_at"])
    return issued


# --------------------------------------------------- déconnexion et appareils (BE-013)
def revoke_session(user: User, device_pk: int) -> None:
    """Déconnexion : révoque l'appareil de la session courante. Idempotent."""
    _revoke(Device.objects.filter(user=user, pk=device_pk))


def revoke_user_device(user: User, public_id: str) -> None:
    """Révoque un appareil de l'utilisateur (identifié par son `device_id`). Idempotent.

    Inexistant et appartenant à un autre utilisateur donnent la même `DeviceNotFoundError`.
    """
    try:
        device_id = uuid.UUID(public_id)
    except ValueError:
        raise DeviceNotFoundError() from None
    _revoke(Device.objects.filter(user=user, device_id=device_id))


def _revoke(queryset: QuerySet[Device]) -> None:
    with transaction.atomic():
        device = queryset.select_for_update().first()
        if device is None:
            raise DeviceNotFoundError()
        _revoke_device(device)


def revoke_devices(devices: QuerySet[Device]) -> None:
    """Révoque chaque appareil encore ouvert et son jeton push. Dans la transaction de
    l'appelant."""
    for device in devices.filter(revoked_at__isnull=True).select_for_update().order_by("pk"):
        _revoke_device(device)


def _revoke_device(device: Device) -> None:
    """Révocation et retrait du jeton push, dans la transaction de l'appelant."""
    device.revoke()
    notification_services.forget_device(device.pk)


# ------------------------------------------------- profil, consentement, suppression (BE-015)
def update_profile(user: User, changes: dict[str, str]) -> User:
    """Applique les champs modifiables du profil (`full_name`, `language`) ; PATCH partiel."""
    if changes:
        for field, value in changes.items():
            setattr(user, field, value)
        user.save(update_fields=list(changes))
    return user


def set_marketing_consent(user: User, granted: bool) -> User:
    """Enregistre le consentement marketing ; l'horodatage ne bouge que si la valeur change."""
    if user.marketing_consent != granted:
        user.marketing_consent = granted
        user.marketing_consent_at = timezone.now()
        user.save(update_fields=["marketing_consent", "marketing_consent_at"])
    return user


def can_become_ambassador(user: User) -> bool:
    """Compte client (ou déjà ambassadeur) actif ; ni pro, ni staff, ni supprimé."""
    return (
        user.is_active
        and not user.is_anonymized
        and not user.is_staff
        and user.role in (User.Role.CLIENT, User.Role.AMBASSADOR)
    )


def make_ambassador(user_id: int) -> str | None:
    """Donne le rôle ambassadeur à un compte client actif (profil accordé par `ambassadors`) ;
    renvoie le rôle qu'il avait. Un changement de rôle révoque les appareils (BE-067).

    None pour un compte pro, staff, désactivé ou supprimé : son rôle n'est pas remplacé.
    """
    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=user_id)
        if not can_become_ambassador(user):
            return None
        previous = str(user.role)
        if previous != User.Role.AMBASSADOR:
            user.role = User.Role.AMBASSADOR
            user.close_admin_sessions()
            user.save(update_fields=["role", "session_version"])
            revoke_devices(Device.objects.filter(user=user))
        return previous


def anonymize_account(user: User) -> None:
    """Supprime le compte : efface les données personnelles et révoque toutes les sessions.

    La ligne `User` est CONSERVÉE (même `id`) pour que les données comptables liées (transactions,
    paiements, écritures de fidélité, avis) gardent leur intégrité référentielle ; seules les
    données qui identifient la personne disparaissent. La vitrine est fermée et vidée, les
    annonces et le programme de fidélité effacés, dans la même transaction. Idempotent. Un événement
    `account.anonymized` (identifiant seul) est publié dans l'outbox, dans la même transaction,
    pour que les autres modules effacent leurs propres données personnelles.
    """
    from . import team_services  # import différé : team_services importe ce module

    with transaction.atomic():
        # Administrateurs d'abord, dans l'ordre : le dernier ne se supprime pas (BE-067).
        if user.role == User.Role.ADMIN:
            team_services.lock_for_removal(user.pk)
        locked = User.objects.select_for_update().get(pk=user.pk)
        if locked.is_anonymized:
            return
        old_phone_hash = locked.phone_hash
        now = timezone.now()
        locked.phone = None
        locked.full_name = ""
        locked.email = locked.email_hash = locked.email_verified_at = None
        EmailChange.objects.filter(user=locked).delete()  # dont l'ancienne adresse non signalée
        locked.is_active = False
        locked.phone_verified_at = None
        locked.marketing_consent = False
        locked.marketing_consent_at = now
        locked.anonymized_at = now
        locked.set_unusable_password()
        locked.save()  # recalcule l'empreinte anonyme (`_sync_phone`)
        Device.objects.filter(user=locked).update(
            revoked_at=now,
            refresh_jti="",
            name="",
            previous_refresh_jti="",
            rotated_refresh_jti="",
            refresh_rotated_at=None,
        )
        # Dans la transaction : la vitrine n'est plus publique dès la réponse, sans dépendre du
        # relais d'événements ; si elle ne peut pas être vidée, le compte n'est pas supprimé.
        # Annonces avant la vitrine : même ordre de verrous qu'une publication (annonce, puis
        # vitrine par sa clé étrangère).
        notification_services.erase_account(locked.pk)
        listing_services.erase_owner_listings(locked.pk)
        # Programme avant la vitrine : une ouverture de carte tient le programme puis, au commit,
        # la vitrine (clé étrangère) ; l'ordre inverse provoque un interblocage.
        loyalty_services.erase_owner_program(locked.pk)
        shop_services.erase_owner_shop(locked.pk)
        trust_services.erase_client_data(locked.pk, old_phone_hash)
        loyalty_services.erase_client_cards(locked.pk, old_phone_hash)
        publish_event("account.anonymized", {"user_id": locked.pk})
    try:
        otp.discard_all(old_phone_hash)
        for purpose in (CONFIRM, LINK):  # dont l'adresse en attente de vérification
            otp.discard_all(code_scope(user.pk, purpose))
    except redis.RedisError:
        logger.error("otp_discard_failed")
    user.refresh_from_db()
