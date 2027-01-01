"""Comptes internes et suspension (BE-067, F-105).

Toute écriture verrouille d'abord, ensemble et dans l'ordre des identifiants, le compte de
l'auteur, celui de la cible et ceux des administrateurs actifs : les droits de l'auteur et le
dernier administrateur sont vérifiés sous ce verrou. Ordre général : comptes, puis appareils,
puis annonces.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import redis
from django.conf import settings
from django.db import transaction
from django.db.models import Q, QuerySet

from apps.core import journal
from apps.core.crypto import blind_index
from apps.core.outbox import publish_event
from apps.listings import listing_services
from apps.shops import services as shop_services

from . import otp
from .errors import (
    AccountAnonymizedError,
    AccountNotEligibleError,
    AccountNotFoundError,
    InvalidPhoneError,
    LastAdminError,
    OwnAccountError,
    SuperuserRequiredError,
    TeamForbiddenError,
)
from .models import Device, User
from .phone import PhoneNumberError, normalize_phone
from .services import enforce_member_quota, revoke_devices

logger = logging.getLogger(__name__)

ACCOUNT_REACTIVATED = "account.reactivated"
EVENT_VERSION = 1


def is_team_account(user: User) -> bool:
    return user.is_staff or user.is_superuser or user.role in User.STAFF_ROLES


def is_team_member(actor: User) -> bool:
    """Modérateur ou administrateur en exercice."""
    return actor.is_active and actor.is_staff and actor.role in User.STAFF_ROLES


def is_administrator(actor: User) -> bool:
    return is_team_member(actor) and actor.role == User.Role.ADMIN


_ACTIVE_ADMINS = Q(role=User.Role.ADMIN, is_staff=True, is_active=True, anonymized_at__isnull=True)


def _lock_accounts(*user_ids: int) -> dict[int, User]:
    rows = User.objects.select_for_update(no_key=True).filter(Q(pk__in=user_ids) | _ACTIVE_ADMINS)
    return {user.pk: user for user in rows.order_by("pk")}


def ensure_not_last_admin(user: User, locked: dict[int, User]) -> None:
    """`locked` : résultat de `_lock_accounts`, donc avec tous les administrateurs actifs."""
    others = [
        other
        for other in locked.values()
        if other.pk != user.pk and is_administrator(other) and not other.is_anonymized
    ]
    if is_administrator(user) and not others:
        raise LastAdminError()


def lock_for_account_edit(actor_id: int, user_id: int) -> None:
    """Fiche de l'admin Django en cours d'enregistrement : mêmes verrous, pris dans le même ordre
    que les écritures qui suivent (BE-067-b). Dans une transaction."""
    _lock_accounts(actor_id, user_id)


def lock_for_removal(user_id: int) -> None:
    """Suppression de compte : refuse celle du dernier administrateur. Dans une transaction."""
    locked = _lock_accounts(user_id)
    user = locked.get(user_id)
    if user is not None:
        ensure_not_last_admin(user, locked)


def _lock_target(
    actor: User, user_id: int, *, allowed: Callable[[User], bool] = is_team_member
) -> tuple[User, User, dict[int, User]]:
    """(auteur, cible, comptes verrouillés), droits de l'auteur vérifiés sur la version en base."""
    locked = _lock_accounts(actor.pk, user_id)
    current = locked.get(actor.pk)
    if current is None or not allowed(current):
        raise TeamForbiddenError()
    if user_id == actor.pk:
        raise OwnAccountError()
    target = locked.get(user_id)
    if target is None or (is_team_account(target) and not is_administrator(current)):
        raise AccountNotFoundError()
    if target.is_superuser and not current.is_superuser:  # comme dans l'admin Django
        raise SuperuserRequiredError()
    if target.is_anonymized:
        raise AccountAnonymizedError()
    return current, target, locked


def _required(reason: str) -> str:
    if not reason.strip():
        raise ValueError("Le motif est obligatoire.")
    return reason


def suspend_account(actor: User, user_id: int, *, reason: str) -> User:
    """Coupe le compte sur-le-champ : sessions, jetons d'accès, codes en attente. La personne ne
    l'apprend qu'à sa prochaine connexion, sans le motif. Rejouable sans nouvelle trace."""
    reason = _required(reason)
    with transaction.atomic():
        _, target, locked = _lock_target(actor, user_id)
        if not target.is_active:
            return target
        ensure_not_last_admin(target, locked)
        target.is_active = False
        target.close_admin_sessions()
        target.save(update_fields=["is_active", "session_version"])
        revoke_devices(Device.objects.filter(user=target))
        # Le temps de boost payé s'arrête tout de suite ; `beat` le relance au retour.
        listing_services.pause_owner_boosts(target.pk)
        journal.record(
            actor.pk,
            journal.Action.ACCOUNT_SUSPENDED,
            target_type="account",
            target_id=target.pk,
            reason=reason,
        )
    try:
        otp.discard_all(target.phone_hash)
    except redis.RedisError:
        # La connexion reste refusée : `is_active` est relu à chaque vérification.
        logger.error("otp_discard_failed")
    return target


def reactivate_account(actor: User, user_id: int, *, reason: str) -> User:
    """Rend la connexion possible ; les anciennes sessions restent mortes."""
    reason = _required(reason)
    with transaction.atomic():
        _, target, _ = _lock_target(actor, user_id)
        if target.is_active:
            return target
        target.is_active = True
        # Aussi au retour : un compte désactivé avant BE-067 gardait ses sessions.
        target.close_admin_sessions()
        target.save(update_fields=["is_active", "session_version"])
        journal.record(
            actor.pk,
            journal.Action.ACCOUNT_REACTIVATED,
            target_type="account",
            target_id=target.pk,
            reason=reason,
        )
        publish_event(ACCOUNT_REACTIVATED, {"version": EVENT_VERSION, "user_id": target.pk})
    return target


# ------------------------------------------------------------------------- rôles internes
def set_team_role(actor: User, user_id: int, role: str, *, reason: str) -> User:
    """Nomme un membre ou change son rôle (administrateur seul). Rejouable : le même rôle ne
    change rien. Tout changement révoque les appareils du compte."""
    reason = _required(reason)
    if role not in User.STAFF_ROLES:
        raise ValueError("Ce rôle n'est pas un rôle de l'équipe.")
    with transaction.atomic():
        _, target, locked = _lock_target(actor, user_id, allowed=is_administrator)
        member = is_team_account(target)
        if member and target.role == role and target.is_staff:
            return target
        if not member and not (target.is_active and target.is_phone_verified):
            raise AccountNotEligibleError()
        if role != User.Role.ADMIN:
            ensure_not_last_admin(target, locked)
        action = journal.Action.TEAM_ROLE_CHANGED if member else journal.Action.TEAM_APPOINTED
        # Droits Django posés avant la nomination, ou liés au rôle perdu : ils ne suivent pas.
        _change_role(
            actor, target, role, action, reason, keep_rights=role == User.Role.ADMIN and member
        )
    return target


def remove_from_team(actor: User, user_id: int, *, reason: str) -> User:
    """Rend au membre son rôle public ; vitrine et profil d'ambassadeur sont intacts."""
    reason = _required(reason)
    with transaction.atomic():
        _, target, locked = _lock_target(actor, user_id, allowed=is_administrator)
        if not is_team_account(target):
            raise AccountNotFoundError()
        ensure_not_last_admin(target, locked)
        role = _public_role(target)
        _change_role(actor, target, role, journal.Action.TEAM_REMOVED, reason, keep_rights=False)
    return target


def _public_role(user: User) -> str:
    """Rôle public d'un membre qui quitte l'équipe : professionnel s'il a une vitrine ou l'était
    à sa nomination, ambassadeur s'il en a le profil, sinon client."""
    from apps.ambassadors import services as ambassador_services  # cycle d'imports

    before = journal.last_details(
        journal.Action.TEAM_APPOINTED, target_type="account", target_id=user.pk
    ).get("from")
    if shop_services.owner_shop(user.pk) is not None or before == User.Role.PRO:
        return User.Role.PRO
    if ambassador_services.has_profile(user.pk):
        return User.Role.AMBASSADOR
    return User.Role.CLIENT


def _change_role(
    actor: User,
    target: User,
    role: str,
    action: str,
    reason: str,
    *,
    keep_rights: bool,
) -> None:
    """Seule écriture d'un rôle interne. Dans la transaction, compte verrouillé."""
    previous = str(target.role)
    target.role = role
    target.is_staff = role in User.STAFF_ROLES
    target.is_superuser = target.is_superuser and role == User.Role.ADMIN
    target.close_admin_sessions()
    target.save(update_fields=["role", "is_staff", "is_superuser", "session_version"])
    if not keep_rights:
        target.groups.clear()
        target.user_permissions.clear()
    revoke_devices(Device.objects.filter(user=target))
    journal.record(
        actor.pk,
        action,
        target_type="account",
        target_id=target.pk,
        reason=reason,
        details={"from": previous, "to": str(role)},
    )


# ------------------------------------------------------- écritures de l'admin Django
PUBLIC_ROLES_SET_BY_HAND = (User.Role.CLIENT, User.Role.PRO)


def set_public_role(actor: User, user_id: int, role: str, *, reason: str = "") -> User:
    """Client ou professionnel, par un administrateur. Appareils révoqués, journalisé. Un compte
    remis de professionnel en client ne redevient pas professionnel en créant une vitrine
    (`professional.lock_shop_creator`)."""
    if role not in PUBLIC_ROLES_SET_BY_HAND:
        raise ValueError("Seuls client et professionnel se choisissent à la main.")
    with transaction.atomic():
        _, target, _ = _lock_target(actor, user_id, allowed=is_administrator)
        if is_team_account(target):
            raise AccountNotFoundError()
        if target.role != role:
            action = journal.Action.ACCOUNT_ROLE_CHANGED
            _change_role(actor, target, role, action, reason, keep_rights=False)
    return target


def record_account_write(
    actor: User,
    user_id: int,
    action: str,
    *,
    reason: str = "",
    details: dict[str, Any] | None = None,
) -> None:
    """Trace d'une écriture de l'admin Django sur un compte : noms de champs, jamais de valeurs."""
    if not is_administrator(actor):
        raise TeamForbiddenError()
    journal.record(
        actor.pk,
        action,
        target_type="account",
        target_id=user_id,
        reason=reason,
        details=details,
    )


# ------------------------------------------------------------------------------ lectures
def team() -> QuerySet[User]:
    """Comptes de l'équipe, supprimés exclus."""
    members = Q(is_staff=True) | Q(is_superuser=True) | Q(role__in=User.STAFF_ROLES)
    return User.objects.filter(members, anonymized_at__isnull=True)


def phone_hint(user: User) -> str:
    return f"**{user.phone[-2:]}" if user.phone else ""


@dataclass(frozen=True)
class AccountCard:
    """Ce que l'équipe voit d'un compte : jamais le numéro entier."""

    id: int
    role: str
    name: str
    phone_hint: str
    is_active: bool
    is_anonymized: bool
    date_joined: datetime
    shop_id: int | None


def account_card(user_id: int) -> AccountCard:
    user = User.objects.get(pk=user_id)
    shop = shop_services.owner_shop(user.pk)
    return AccountCard(
        id=user.pk,
        role=user.role,
        name=user.full_name,
        phone_hint=phone_hint(user),
        is_active=user.is_active,
        is_anonymized=user.is_anonymized,
        date_joined=user.date_joined,
        shop_id=None if shop is None else shop.id,
    )


def find_account(
    actor: User,
    *,
    account_id: int | None = None,
    phone: str | None = None,
    shop_id: int | None = None,
) -> int:
    """Identifiant du compte désigné par un seul critère. Quota par membre : la recherche par
    numéro dit si un compte existe."""
    if not is_team_member(actor):
        raise TeamForbiddenError()
    enforce_member_quota(
        f"accounts:lookup:quota:{actor.pk}",
        limit=int(settings.ACCOUNT_LOOKUP_LIMIT),
        window_seconds=int(settings.ACCOUNT_LOOKUP_WINDOW_SECONDS),
        scope="account_lookup",
    )
    if phone is not None:
        try:
            found = User.objects.filter(phone_hash=blind_index(normalize_phone(phone)))
        except PhoneNumberError:
            raise InvalidPhoneError() from None
    elif shop_id is not None:
        shop = shop_services.shop_ref(shop_id)
        found = User.objects.none() if shop is None else User.objects.filter(pk=shop.owner_id)
    elif account_id is not None:
        found = User.objects.filter(pk=account_id)
    else:
        found = User.objects.none()
    user = found.first()
    if user is None or (is_team_account(user) and not is_administrator(actor)):
        raise AccountNotFoundError()
    return user.pk
