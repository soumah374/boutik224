"""Services du module accounts."""

from __future__ import annotations

import enum
import hmac
import json
import logging
import uuid
from dataclasses import dataclass

import redis
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import QuerySet
from django.utils import timezone
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.client_ip import ip_bucket
from apps.core.crypto import DecryptionError, TokenExpiredError, blind_index, decrypt, encrypt
from apps.core.exceptions import RateLimitedError
from apps.core.outbox import publish_event
from apps.core.rate_limit import hit
from apps.core.redis_client import get_redis
from apps.core.sms_service import send_sms

from . import metrics, otp, tokens
from .errors import (
    AccountDisabledError,
    DeviceNotFoundError,
    InvalidOtpError,
    InvalidPhoneError,
    InvalidTokenError,
    OtpUnavailableError,
    VerificationUnavailableError,
)
from .models import Device, User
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


def request_otp(raw_phone: str, client_ip: str) -> None:
    """Génère un code OTP, en stocke le hash et l'envoie par SMS.

    Identique que le numéro corresponde à un compte ou non (connexion comme inscription) : aucune
    lecture de la base. Ordre : quota IP (compte aussi les numéros invalides) -> validation ->
    quota du numéro -> génération et stockage -> envoi. Lève `RateLimitedError`,
    `InvalidPhoneError` ou `OtpUnavailableError`. Le code et le numéro ne sont jamais journalisés.
    """
    try:
        _enforce_quota(
            f"otp:quota:ip:{blind_index(ip_bucket(client_ip))}",
            limit=int(settings.OTP_IP_LIMIT),
            window_seconds=int(settings.OTP_IP_WINDOW_SECONDS),
            scope="otp_ip",
        )
        try:
            phone = normalize_phone(raw_phone)
        except PhoneNumberError:
            raise InvalidPhoneError() from None
        phone_hash = blind_index(phone)
        _enforce_quota(
            f"otp:quota:phone:{phone_hash}",
            limit=int(settings.OTP_PHONE_LIMIT),
            window_seconds=int(settings.OTP_PHONE_WINDOW_SECONDS),
            scope="otp_phone",
        )
        code = otp.generate_code()
        otp.store_code(phone_hash, code)
    except redis.RedisError:
        # Échec fermé : sans quotas fiables, on n'envoie pas de SMS (coût, abus).
        logger.error("otp_redis_unavailable")
        raise OtpUnavailableError() from None

    try:
        _enqueue_otp_sms(phone, code)
    except Exception as exc:  # broker injoignable ou message refusé : jamais de détail journalisé
        logger.error("otp_enqueue_failed", extra={"error_type": type(exc).__name__})
        metrics.OTP_ENQUEUE_FAILED.inc()
        _discard_quietly(phone_hash)
        raise OtpUnavailableError() from None


def _enqueue_otp_sms(phone: str, code: str) -> None:
    """Publie le message d'envoi : la requête HTTP ne dépend plus du fournisseur SMS.

    Le code ne transite jamais en clair par le broker : le message porte un jeton Fernet (numéro
    et code) qui n'est lisible qu'avec `FIELD_ENCRYPTION_KEYS`, et expire avec le code
    (`OTP_TTL_SECONDS`). La publication est bornée (peu d'essais, courts) pour ne pas bloquer la
    requête si le broker est lent ; son échec rend 503 et supprime le code.
    """
    from . import tasks  # import différé : tasks importe ce module

    token = encrypt(json.dumps({"p": phone, "c": code}))
    tasks.send_otp_sms.apply_async(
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


class OtpSmsOutcome(enum.Enum):
    SENT = "sent"
    STALE = "stale"  # code remplacé ou expiré : rien à envoyer
    DUPLICATE = "duplicate"  # déjà envoyé (redélivrance du message)
    ABANDONED = "abandoned"  # redélivrances trop nombreuses
    INVALID = "invalid"  # message illisible : abandon définitif, sans réessai


def deliver_otp_sms(delivery_id: str, token: str, *, redelivered: bool = False) -> OtpSmsOutcome:
    """Envoie le SMS d'un message de la file (exécuté par le worker).

    Idempotent : un message redélivré par le broker n'envoie pas deux SMS (marqueur `done`) et les
    redélivrances sont bornées par `OTP_SMS_MAX_ATTEMPTS`. N'envoie jamais un code qui n'est plus
    le code valide du numéro. Lève l'erreur du fournisseur (ou de Redis) pour déclencher un
    nouvel essai.
    """
    try:
        uuid.UUID(delivery_id)
        data = json.loads(decrypt(token, ttl=int(settings.OTP_TTL_SECONDS)))
        phone, code = str(data["p"]), str(data["c"])
    except TokenExpiredError:
        return OtpSmsOutcome.STALE  # resté en file plus longtemps que le code : rien à envoyer
    except (ValueError, KeyError, TypeError, DecryptionError):
        return OtpSmsOutcome.INVALID
    phone_hash = blind_index(phone)
    client = get_redis()
    ttl = int(settings.OTP_TTL_SECONDS)
    if client.exists(f"otp:sms:done:{delivery_id}"):
        return OtpSmsOutcome.DUPLICATE
    if redelivered:
        counter = f"otp:sms:redelivered:{delivery_id}"
        deliveries = int(client.incr(counter))
        client.expire(counter, ttl)
        if deliveries >= int(settings.OTP_SMS_MAX_ATTEMPTS):
            return OtpSmsOutcome.ABANDONED
    if not otp.is_current_code(phone_hash, code):
        return OtpSmsOutcome.STALE
    send_sms(phone, otp_sms_text(code), purpose="otp")
    client.set(f"otp:sms:done:{delivery_id}", 1, ex=ttl)
    return OtpSmsOutcome.SENT


def abandon_otp_sms(token: str, *, error_type: str) -> None:
    """Dernier essai raté : le code inutilisable est supprimé et l'échec signalé (sans secret)."""
    metrics.OTP_SMS_FAILED.inc()
    logger.error("otp_sms_failed", extra={"error_type": error_type})
    try:
        data = json.loads(decrypt(token))
        otp.discard_if_current(blind_index(str(data["p"])), str(data["c"]))
    except (ValueError, KeyError, TypeError, DecryptionError, redis.RedisError):
        logger.error("otp_discard_failed")


def _discard_quietly(phone_hash: str) -> None:
    try:
        otp.discard_code(phone_hash)
    except redis.RedisError:
        logger.error("otp_discard_failed")


@dataclass(frozen=True)
class LoginResult:
    tokens: tokens.IssuedTokens
    is_new_user: bool


def enforce_verify_quota(client_ip: str) -> None:
    """Quota anti-force-brute par IP de POST /auth/verify/ (compte aussi les requêtes invalides)."""
    try:
        _enforce_quota(
            f"otp:verify:quota:ip:{blind_index(ip_bucket(client_ip))}",
            limit=int(settings.VERIFY_IP_LIMIT),
            window_seconds=int(settings.VERIFY_IP_WINDOW_SECONDS),
            scope="verify_ip",
        )
    except redis.RedisError:
        logger.error("otp_redis_unavailable")
        raise VerificationUnavailableError() from None


def verify_otp(
    raw_phone: str, code: str, device_id: uuid.UUID, device_name: str = ""
) -> LoginResult:
    """Vérifie le code OTP, crée ou retrouve l'utilisateur et émet les jetons de l'appareil.

    Toute cause d'échec du code (faux, expiré, invalidé, jamais demandé, numéro inconnu) lève la
    même `InvalidOtpError` : la base n'est lue qu'après la preuve du code. Le code est à usage
    unique et les essais sont comptés de façon atomique dans Redis (`otp.consume_attempt`).
    """
    try:
        phone = normalize_phone(raw_phone)
    except PhoneNumberError:
        raise InvalidPhoneError() from None
    try:
        proven = otp.consume_attempt(blind_index(phone), code)
    except redis.RedisError:
        logger.error("otp_redis_unavailable")
        raise VerificationUnavailableError() from None
    if not proven:
        raise InvalidOtpError()
    with transaction.atomic():
        user, created = _get_or_create_user(phone)
        if not user.is_active:
            raise AccountDisabledError()
        if user.phone_verified_at is None:
            user.mark_phone_verified()
        device = _register_device(user, device_id, device_name)
        issued = tokens.issue_tokens(user, device)
        device.refresh_jti = issued.refresh_jti  # remplace (révoque) l'ancien refresh de l'appareil
        device.save(update_fields=["refresh_jti"])
    return LoginResult(tokens=issued, is_new_user=created)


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
    device.last_seen_at = timezone.now()
    device.revoked_at = None
    device.save(update_fields=["name", "last_seen_at", "revoked_at"])
    return device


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


def refresh_session(raw_refresh: str) -> tokens.IssuedTokens:
    """Rotation du jeton de rafraîchissement avec détection de réutilisation.

    Famille = l'appareil (`Device`) : il porte le SEUL `jti` valide. Un jeton signé par nous dont
    le `jti` n'est pas le courant a donc forcément été émis puis remplacé : c'est une réutilisation
    et l'appareil est révoqué (le jeton légitime obtenu par rotation meurt aussi). Un jeton forgé,
    expiré ou mal typé échoue AVANT d'atteindre la base : il ne peut révoquer personne.
    La ligne de l'appareil est verrouillée (`SELECT ... FOR UPDATE`) : de deux rafraîchissements
    simultanés du même jeton, le second voit le `jti` déjà remplacé (réutilisation).
    Toute cause d'échec lève la même `InvalidTokenError`.
    """
    user_pk, device_pk, jti = _decode_refresh(raw_refresh)
    reuse = False
    with transaction.atomic():
        device = (
            Device.objects.select_for_update(of=("self",))
            .select_related("user")
            .filter(pk=device_pk, user_id=user_pk)
            .first()
        )
        if device is None or device.is_revoked:
            raise InvalidTokenError()
        if not hmac.compare_digest(jti, device.refresh_jti):
            device.revoke()
            reuse = True
        elif not device.user.is_active:
            raise InvalidTokenError()
        else:
            issued = tokens.issue_tokens(device.user, device)
            device.refresh_jti = issued.refresh_jti
            device.last_seen_at = timezone.now()
            device.save(update_fields=["refresh_jti", "last_seen_at"])
    if reuse:  # hors du bloc atomique : la révocation est validée avant la réponse 401
        logger.warning(
            "refresh_token_reuse_detected",
            extra={"device_pk": device.pk, "user_pk": device.user_id},
        )
        raise InvalidTokenError()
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
        device.revoke()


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


def anonymize_account(user: User) -> None:
    """Supprime le compte : efface les données personnelles et révoque toutes les sessions.

    La ligne `User` est CONSERVÉE (même `id`) pour que les données comptables liées (transactions,
    paiements, écritures de fidélité, avis) gardent leur intégrité référentielle ; seules les
    données qui identifient la personne disparaissent. Idempotent. Un événement
    `account.anonymized` (identifiant seul) est publié dans l'outbox, dans la même transaction,
    pour que les autres modules effacent leurs propres données personnelles.
    """
    with transaction.atomic():
        locked = User.objects.select_for_update().get(pk=user.pk)
        if locked.is_anonymized:
            return
        old_phone_hash = locked.phone_hash
        now = timezone.now()
        locked.phone = None
        locked.full_name = ""
        locked.is_active = False
        locked.phone_verified_at = None
        locked.marketing_consent = False
        locked.marketing_consent_at = now
        locked.anonymized_at = now
        locked.set_unusable_password()
        locked.save()  # recalcule l'empreinte anonyme (`_sync_phone`)
        Device.objects.filter(user=locked).update(revoked_at=now, refresh_jti="", name="")
        publish_event("account.anonymized", {"user_id": locked.pk})
    _discard_quietly(old_phone_hash)
    user.refresh_from_db()
