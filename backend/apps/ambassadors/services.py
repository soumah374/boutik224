"""Logique métier des ambassadeurs."""

from __future__ import annotations

import logging
import secrets
from datetime import datetime

import redis
from django.conf import settings
from django.contrib.gis.geos import Point
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from apps.accounts import services as account_services
from apps.accounts.models import User
from apps.core import journal
from apps.core.client_ip import ip_bucket
from apps.core.crypto import blind_index
from apps.core.exceptions import RateLimitedError
from apps.core.rate_limit import RateLimitResult, hit, refund
from apps.shops import services as shop_services

from . import selectors
from .errors import (
    AdminRequiredError,
    AlreadyReferredError,
    AmbassadorInactiveError,
    AmbassadorIneligibleError,
    CommissionUnpricedError,
    InvalidAmbassadorCodeError,
    NotAmbassadorError,
    NotProfessionalError,
    OwnRecordError,
    ReferralTooLateError,
    SelfReferralError,
    ShopRequiredError,
    VisitedShopClosedError,
    VisitedShopLocationMissingError,
    VisitedShopNotFoundError,
    VisitedShopPlaceMissingError,
    VisitLocationRequiredError,
    VisitTooFarError,
)
from .models import (
    CODE_ALPHABET,
    CODE_LENGTH,
    AmbassadorProfile,
    Commission,
    CommissionRate,
    FieldVisit,
    Registration,
)

logger = logging.getLogger(__name__)

MAX_CODE_ATTEMPTS = 5


def is_admin(actor: User) -> bool:
    return actor.is_active and (actor.is_superuser or actor.role == User.Role.ADMIN)


def ensure_admin(actor: User) -> None:
    if not is_admin(actor):
        raise AdminRequiredError()


def _ensure_not_own(actor: User, ambassador_user_id: int) -> None:
    if actor.pk == ambassador_user_id:
        raise OwnRecordError()


def has_profile(user_id: int) -> bool:
    return selectors.profile_of(user_id) is not None


def can_set_rates(actor: User) -> bool:
    """Le barème fixe le montant des commissions : un administrateur qui a un profil
    d'ambassadeur, même désactivé, n'y touche pas (BE-067)."""
    return is_admin(actor) and not has_profile(actor.pk)


def _journal(actor: User, action: str, target_type: str, target_id: int, **details: object) -> None:
    journal.record(actor.pk, action, target_type=target_type, target_id=target_id, details=details)


def is_eligible(user: User) -> bool:
    return account_services.can_become_ambassador(user)


def _new_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def normalize_code(raw: str) -> str:
    return "".join(raw.split()).replace("-", "").upper()


@transaction.atomic
def grant_ambassador(actor: User, user: User) -> AmbassadorProfile:
    """Accorde le profil (administrateur seul, pas d'auto-inscription). Idempotent."""
    ensure_admin(actor)
    previous = account_services.make_ambassador(user.pk)
    if previous is None:
        raise AmbassadorIneligibleError()
    user.refresh_from_db()
    existing = AmbassadorProfile.objects.filter(user=user).first()
    if existing is not None:
        if previous != user.role:
            _journal_grant(actor, user, previous)
        return existing
    for _ in range(MAX_CODE_ATTEMPTS):
        try:
            with transaction.atomic():
                profile = AmbassadorProfile.objects.create(user=user, code=_new_code())
                _journal_grant(actor, user, previous)
                return profile
        except IntegrityError:
            existing = AmbassadorProfile.objects.filter(user=user).first()
            if existing is not None:
                return existing
    raise IntegrityError("Aucun code ambassadeur libre.")


def _journal_grant(actor: User, user: User, previous: str) -> None:
    _journal(
        actor,
        journal.Action.AMBASSADOR_GRANTED,
        "account",
        user.pk,
        **{"from": previous, "to": str(user.role)},
    )


@transaction.atomic
def set_ambassador_active(actor: User, profile_id: int, active: bool) -> AmbassadorProfile:
    ensure_admin(actor)
    profile = AmbassadorProfile.objects.select_for_update().get(pk=profile_id)
    _ensure_not_own(actor, profile.user_id)
    if profile.is_active != active:
        profile.is_active = active
        profile.save(update_fields=["is_active"])
        action = (
            journal.Action.AMBASSADOR_CODE_ENABLED
            if active
            else journal.Action.AMBASSADOR_CODE_DISABLED
        )
        _journal(actor, action, "ambassador", profile.pk)
    return profile


def _code_quota_keys(user: User, client_ip: str) -> tuple[str, str]:
    return (
        f"ambassadors:code:quota:user:{user.pk}",
        f"ambassadors:code:quota:ip:{blind_index(ip_bucket(client_ip))}",
    )


def _refund_code_quota(user: User, client_ip: str) -> None:
    """Une saisie juste ne compte pas : plusieurs vitrines s'inscrivent souvent par la même IP."""
    try:
        for key in _code_quota_keys(user, client_ip):
            refund(key, window_seconds=int(settings.AMBASSADOR_CODE_WINDOW_SECONDS))
    except redis.RedisError:
        logger.error("ambassador_code_quota_refund_failed")


def _enforce_code_quota(user: User, client_ip: str) -> None:
    """Essais de codes limités par compte et par IP. Ouvert si Redis est indisponible."""
    for key in _code_quota_keys(user, client_ip):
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
    attached = _attach(owner, raw_code)
    _refund_code_quota(owner, client_ip)
    return attached


def _attach(owner: User, raw_code: str) -> tuple[Registration, bool]:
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


# ------------------------------------------------------------------------- ordre des verrous
def _lock_accounts(*user_ids: int) -> None:
    """Toujours en premier : compte, puis vitrine, puis inscription. C'est l'ordre du scan du QR
    et de la suppression d'un compte ; prendre le compte après provoque un interblocage."""
    accounts = User.objects.select_for_update(no_key=True).filter(pk__in=user_ids)
    list(accounts.order_by("pk"))


# ------------------------------------------------------------------------------ commissions
@transaction.atomic
def record_activation(shop_id: int) -> None:
    """Vitrine activée : commission due si l'ambassadeur l'a visitée. Rejouable : la vitrine
    suspendue puis rétablie, ou l'événement redélivré, ne créent rien de plus."""
    found = selectors.registration_of_shop(shop_id)
    if found is None:
        return
    _lock_accounts(found.ambassador.user_id)
    registration = selectors.locked_registration_of_shop(shop_id)
    if registration is not None:
        _settle_commission(registration)


def record_owner_activation(user_id: int) -> None:
    """Compte réactivé (BE-067) : reprend la commission que sa suspension a différée. Rejouable."""
    shop = shop_services.owner_shop(user_id)
    if shop is not None:
        record_activation(shop.id)


def _settle_commission(registration: Registration) -> None:
    """Ouvre la commission quand la vitrine a été activée ET visitée par son ambassadeur, à la date
    où les deux sont réunies. Rien si l'équipe a retiré le badge (visite contestée), si la vitrine
    ou le compte du professionnel est suspendu (ce sera au rétablissement) ni si l'ambassadeur a
    supprimé son compte. À appeler avec l'inscription verrouillée."""
    shop = shop_services.shop_ref(registration.shop_id)
    if registration.badge_revoked_at is not None or shop is None or not shop.is_public:
        return
    # Relu sous verrou : une suppression du compte en cours est attendue, puis respectée.
    ambassador = User.objects.select_for_update(no_key=True).get(pk=registration.ambassador.user_id)
    if ambassador.is_anonymized:
        return
    activated_at = shop_services.activation_date(registration.shop_id)
    visited_at = selectors.first_visit(registration.shop_id, ambassador.pk)
    if activated_at is None or visited_at is None:
        return
    earned_at = max(activated_at, visited_at)
    Commission.objects.get_or_create(
        registration=registration,
        defaults={"earned_at": earned_at, "amount": _amount_at(earned_at)},
    )


def _amount_at(moment: datetime) -> int | None:
    rate = selectors.rate_at(moment)
    return None if rate is None else rate.amount


def _locked_commission(actor: User, commission_id: int) -> Commission:
    """Commission verrouillée, sur laquelle `actor` peut agir : jamais la sienne."""
    ensure_admin(actor)
    commission = Commission.objects.select_for_update().get(pk=commission_id)
    _ensure_not_own(actor, commission.registration.ambassador.user_id)
    return commission


@transaction.atomic
def price_commission(actor: User, commission_id: int) -> Commission:
    """Pose le montant d'une commission en attente : barème en vigueur à sa date
    (`earned_at`), à défaut celui d'aujourd'hui. Un montant déjà posé ne change pas."""
    commission = _locked_commission(actor, commission_id)
    if commission.amount is None and commission.status == Commission.Status.DUE:
        amount = _amount_at(commission.earned_at) or _amount_at(timezone.now())
        if amount is None:
            raise CommissionUnpricedError()
        commission.amount = amount
        commission.save(update_fields=["amount"])
        _journal(
            actor, journal.Action.COMMISSION_PRICED, "commission", commission.pk, amount=amount
        )
    return commission


@transaction.atomic
def mark_commission_paid(actor: User, commission_id: int) -> Commission:
    """Constate un versement fait hors de la plateforme (aucun versement réel ici)."""
    commission = _locked_commission(actor, commission_id)
    commission.transition_to(Commission.Status.PAID)
    _journal(
        actor,
        journal.Action.COMMISSION_PAID,
        "commission",
        commission.pk,
        amount=commission.amount,
    )
    return commission


@transaction.atomic
def cancel_commission(actor: User, commission_id: int) -> Commission:
    commission = _locked_commission(actor, commission_id)
    commission.transition_to(Commission.Status.CANCELLED)
    _journal(
        actor,
        journal.Action.COMMISSION_CANCELLED,
        "commission",
        commission.pk,
        amount=commission.amount,
    )
    return commission


@transaction.atomic
def create_commission_rate(
    actor: User, *, amount: int, effective_from: datetime | None
) -> CommissionRate:
    """Ajoute une ligne au barème (dès maintenant si aucune date)."""
    ensure_admin(actor)
    if not can_set_rates(actor):
        raise OwnRecordError()
    rate = CommissionRate.objects.create(
        amount=amount, effective_from=effective_from or timezone.now()
    )
    _journal(
        actor,
        journal.Action.COMMISSION_RATE_CREATED,
        "commission_rate",
        rate.pk,
        amount=amount,
        effective_from=rate.effective_from.isoformat(),
    )
    return rate


# ------------------------------------------------------------------------ vérification terrain
def _is_staff(actor: User) -> bool:
    return actor.is_active and actor.is_staff and actor.role in User.STAFF_ROLES


def require_profile(user: User) -> AmbassadorProfile:
    profile = selectors.profile_of(user.pk)
    if profile is None:
        raise NotAmbassadorError()
    return profile


def _is_team(actor: User) -> bool:
    return actor.is_superuser or _is_staff(actor)


def _acts_as_team(actor: User, registration: Registration | None) -> bool:
    """Membre de l'équipe agissant comme tel : sur sa propre inscription, il reste un ambassadeur
    (preuve de présence, code actif, aucun pouvoir sur le retrait du badge)."""
    own = registration is not None and registration.ambassador.user_id == actor.pk
    return _is_team(actor) and not own


def _ensure_can_verify(actor: User, registration: Registration | None) -> None:
    """L'équipe, ou l'ambassadeur actif sur ses propres inscriptions."""
    if _acts_as_team(actor, registration):
        return
    profile = require_profile(actor)
    if not profile.is_active:
        raise AmbassadorInactiveError()
    if registration is None or registration.ambassador_id != profile.pk:
        raise VisitedShopNotFoundError()


_PROXIMITY_ERRORS = {
    "no_location": VisitedShopLocationMissingError,
    "no_position": VisitLocationRequiredError,
    "too_far": VisitTooFarError,
}


def _count_visit_attempt(registration: Registration) -> tuple[str, RateLimitResult] | None:
    """Compte l'essai avant de le juger : la limite tient sous concurrence. Ouvert si Redis est
    indisponible, comme le quota du code."""
    key = f"ambassadors:visit:refusals:registration:{registration.pk}"
    try:
        result = hit(
            key,
            limit=int(settings.AMBASSADOR_VISIT_REFUSAL_LIMIT),
            window_seconds=int(settings.AMBASSADOR_VISIT_REFUSAL_WINDOW_SECONDS),
        )
    except redis.RedisError:
        logger.error("ambassador_visit_quota_unavailable")
        return None
    return key, result


def _refund_visit_attempt(key: str) -> None:
    """Seuls les refus pour distance comptent."""
    try:
        refund(key, window_seconds=int(settings.AMBASSADOR_VISIT_REFUSAL_WINDOW_SECONDS))
    except redis.RedisError:
        logger.error("ambassador_visit_quota_refund_failed")


def _log_refusal(reason: str, registration: Registration) -> None:
    """Identifiants seulement : ni position ni distance."""
    logger.warning(
        "ambassador_visit_refused reason=%s registration=%s ambassador=%s",
        reason,
        registration.pk,
        registration.ambassador_id,
    )


def _ensure_on_the_spot(registration: Registration, location: tuple[float, float] | None) -> None:
    """Preuve de présence, avec un quota de refus pour distance par inscription : une fois atteint,
    même un essai proche attend, sans quoi des essais répétés finiraient par tomber juste."""
    refusal = shop_services.proximity_refusal(registration.shop_id, location)
    if refusal is not None and refusal != "too_far":
        _log_refusal(refusal, registration)
        raise _PROXIMITY_ERRORS[refusal]()
    counted = _count_visit_attempt(registration)
    if counted is not None and not counted[1].allowed:
        _log_refusal("rate_limited", registration)
        raise RateLimitedError(retry_after=counted[1].retry_after)
    if refusal is None:
        if counted is not None:
            _refund_visit_attempt(counted[0])
        return
    _log_refusal(refusal, registration)
    if counted is not None and counted[1].count == int(settings.AMBASSADOR_VISIT_REFUSAL_LIMIT):
        logger.warning(
            "ambassador_visit_quota_reached registration=%s ambassador=%s",
            registration.pk,
            registration.ambassador_id,
        )
    raise VisitTooFarError()


def _record_visit(
    actor: User,
    shop_id: int,
    registration: Registration | None,
    at: datetime,
    location: tuple[float, float] | None,
) -> tuple[FieldVisit, bool]:
    """Visite du jour, créée au besoin. Celle d'un ambassadeur n'est enregistrée que sur place ;
    la rejouer ne redemande aucune preuve et ne change rien. Vitrine verrouillée par l'appelant."""
    existing = selectors.visit_on(shop_id, actor.pk, at.date())
    if existing is not None:
        return existing, False
    if registration is not None and not _acts_as_team(actor, registration):
        _ensure_on_the_spot(registration, location)
    visit = FieldVisit.objects.create(
        shop_id=shop_id,
        visitor=actor,
        visited_on=at.date(),
        visited_at=at,
        location=None if location is None else Point(location[1], location[0], srid=4326),
    )
    return visit, True


@transaction.atomic
def record_field_visit(
    actor: User, shop_id: int, *, location: tuple[float, float] | None = None
) -> tuple[FieldVisit, bool]:
    """Enregistre la visite (une par personne, vitrine et jour), pose le badge et ouvre la
    commission d'une vitrine déjà active.

    Un ambassadeur doit se trouver à 500 m au plus de la position de la vitrine (preuve de
    présence), sinon rien n'est enregistré. L'équipe n'a aucune position à donner. Sur sa propre
    inscription, un membre de l'équipe est traité comme un ambassadeur.

    Rejouer la visite du jour ne change rien, sauf pour l'équipe, qui peut remettre un badge. Après
    un retrait par l'équipe, les visites de l'ambassadeur sont tracées sans rendre le badge.
    """
    # Comptes (auteur et ambassadeur de la vitrine), puis vitrine, puis inscription. Lue ici sans
    # verrou : une inscription ne change pas d'ambassadeur, et une vitrine rattachée entre-temps
    # n'a jamais été active, donc sans commission à ouvrir.
    found = selectors.registration_of_shop(shop_id)
    _lock_accounts(actor.pk, *([] if found is None else [found.ambassador.user_id]))
    refusal = shop_services.visit_refusal(shop_id)
    registration = selectors.locked_registration_of_shop(shop_id)
    _ensure_can_verify(actor, registration)
    if refusal == "closed":
        raise VisitedShopClosedError()
    if refusal == "no_place":
        raise VisitedShopPlaceMissingError()
    now = timezone.now()
    visit, created = _record_visit(actor, shop_id, registration, now, location)
    if _acts_as_team(actor, registration):
        if registration is not None and registration.badge_revoked_at is not None:
            registration.badge_revoked_at = None
            registration.save(update_fields=["badge_revoked_at"])
        shop_services.mark_field_verified(shop_id, now, visited=location)
        _journal(actor, journal.Action.FIELD_VERIFICATION_RECORDED, "shop", shop_id)
    elif created and registration is not None and registration.badge_revoked_at is None:
        shop_services.mark_field_verified(shop_id, now, visited=location)
    if registration is not None:
        _settle_commission(registration)
    return visit, created


@transaction.atomic
def revoke_field_verification(actor: User, shop_id: int) -> None:
    """Retire le badge (visite de complaisance) ; les visites restent tracées. L'ambassadeur ne
    pourra pas le remettre : il faudra une visite de l'équipe."""
    if not _is_team(actor):
        raise AdminRequiredError("Réservé à l'équipe Boutik224.")
    shop_services.clear_field_verification(shop_id)
    Registration.objects.filter(shop_id=shop_id).update(badge_revoked_at=timezone.now())
    _journal(actor, journal.Action.FIELD_VERIFICATION_REVOKED, "shop", shop_id)


# ------------------------------------------------------------------- suppression de compte
@transaction.atomic
def erase_account(user_id: int) -> None:
    """RGPD. Professionnel : positions des visites de sa vitrine effacées. Ambassadeur : code
    désactivé, positions de ses visites effacées. Inscriptions et commissions, sans donnée
    personnelle, sont gardées. Rejouable."""
    AmbassadorProfile.objects.filter(user_id=user_id).update(is_active=False)
    visits = Q(visitor_id=user_id)
    shop = shop_services.owner_shop(user_id)
    if shop is not None:
        visits |= Q(shop_id=shop.id)
    FieldVisit.objects.filter(visits, location__isnull=False).update(location=None)
