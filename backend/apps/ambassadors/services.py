"""Logique métier des ambassadeurs."""

from __future__ import annotations

import logging
import secrets

import redis
from django.conf import settings
from django.db import IntegrityError, transaction

from apps.accounts import services as account_services
from apps.accounts.models import User
from apps.core.client_ip import ip_bucket
from apps.core.crypto import blind_index
from apps.core.exceptions import RateLimitedError
from apps.core.rate_limit import hit
from apps.shops import services as shop_services

from . import selectors
from .errors import (
    AdminRequiredError,
    AlreadyReferredError,
    AmbassadorIneligibleError,
    InvalidAmbassadorCodeError,
    NotProfessionalError,
    ReferralTooLateError,
    SelfReferralError,
    ShopRequiredError,
)
from .models import CODE_ALPHABET, CODE_LENGTH, AmbassadorProfile, Registration

logger = logging.getLogger(__name__)

MAX_CODE_ATTEMPTS = 5


def ensure_admin(actor: User) -> None:
    if not (actor.is_active and (actor.is_superuser or actor.role == User.Role.ADMIN)):
        raise AdminRequiredError()


def _new_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def normalize_code(raw: str) -> str:
    return "".join(raw.split()).replace("-", "").upper()


@transaction.atomic
def grant_ambassador(actor: User, user: User) -> AmbassadorProfile:
    """Accorde le profil (administrateur seul, pas d'auto-inscription). Idempotent."""
    ensure_admin(actor)
    if not account_services.make_ambassador(user.pk):
        raise AmbassadorIneligibleError()
    user.refresh_from_db()
    existing = AmbassadorProfile.objects.filter(user=user).first()
    if existing is not None:
        return existing
    for _ in range(MAX_CODE_ATTEMPTS):
        try:
            with transaction.atomic():
                return AmbassadorProfile.objects.create(user=user, code=_new_code())
        except IntegrityError:
            existing = AmbassadorProfile.objects.filter(user=user).first()
            if existing is not None:
                return existing
    raise IntegrityError("Aucun code ambassadeur libre.")


@transaction.atomic
def set_ambassador_active(actor: User, profile_id: int, active: bool) -> AmbassadorProfile:
    ensure_admin(actor)
    profile = AmbassadorProfile.objects.select_for_update().get(pk=profile_id)
    profile.is_active = active
    profile.save(update_fields=["is_active"])
    return profile


def _enforce_code_quota(user: User, client_ip: str) -> None:
    """Essais de codes limités par compte et par IP. Ouvert si Redis est indisponible."""
    keys = (
        f"ambassadors:code:quota:user:{user.pk}",
        f"ambassadors:code:quota:ip:{blind_index(ip_bucket(client_ip))}",
    )
    for key in keys:
        try:
            result = hit(
                key,
                limit=int(settings.AMBASSADOR_CODE_LIMIT),
                window_seconds=int(settings.AMBASSADOR_CODE_WINDOW_SECONDS),
            )
        except redis.RedisError:
            logger.error("ambassador_code_quota_unavailable")
            return
        if not result.allowed:
            raise RateLimitedError(retry_after=result.retry_after)


def attach_referral(owner: User, raw_code: str, *, client_ip: str) -> tuple[Registration, bool]:
    """Le professionnel rattache SA vitrine au code saisi ; renvoie `(inscription, créée)`.

    Permis avant la première activation seulement. Rejouer le même code est sans effet.
    """
    if owner.role != User.Role.PRO:
        raise NotProfessionalError()
    _enforce_code_quota(owner, client_ip)
    with transaction.atomic():
        # Verrou de la vitrine : une activation concurrente attend la fin du rattachement.
        locked = shop_services.lock_owner_shop(owner.pk)
        if locked is None:
            raise ShopRequiredError()
        shop, never_active = locked
        existing = selectors.registration_of_shop(shop.id)
        code = normalize_code(raw_code)
        if existing is not None:
            if existing.ambassador.code == code:
                return existing, False
            raise AlreadyReferredError()
        if not never_active:
            raise ReferralTooLateError()
        ambassador = selectors.usable_ambassador(code)
        if ambassador is None:
            raise InvalidAmbassadorCodeError()
        if ambassador.user_id == owner.pk:
            raise SelfReferralError()
        return Registration.objects.create(ambassador=ambassador, shop_id=shop.id), True
