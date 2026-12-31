"""Paramétrage des tarifs et des durées métier (BE-065, F-103), administrateurs seuls.

La valeur change dans son module ; la trace est écrite dans la même transaction, seulement si
quelque chose a changé (une demande rejouée n'écrit rien).
"""

from datetime import datetime

from django.db import transaction
from django.db.models import QuerySet

from apps.accounts.models import User
from apps.core import parameters
from apps.payments import tariff_services
from apps.referentials import selectors as referential_selectors

from .errors import ContentNotFoundError, SettingsForbiddenError, UnknownCommuneError
from .models import SettingChange

REASON_MAX_LENGTH = 500
_Kind = SettingChange.Kind


def is_administrator(user: User) -> bool:
    return user.is_active and user.is_staff and user.role == User.Role.ADMIN


def _check(actor: User) -> None:
    if not is_administrator(actor):
        raise SettingsForbiddenError()


@transaction.atomic
def create_tariff(
    actor: User,
    *,
    product: str,
    duration_days: int,
    amount: int,
    reason: str,
    commune: str | None = None,
    effective_from: datetime | None = None,
) -> tariff_services.TariffWrite:
    _check(actor)
    zone = None
    if commune is not None:
        zone = referential_selectors.active_commune(commune)
        if zone is None:
            raise UnknownCommuneError()
    written = tariff_services.create_tariff(
        product=product,
        duration_days=duration_days,
        commune_id=None if zone is None else zone.pk,
        amount=amount,
        effective_from=effective_from,
    )
    if written.created:
        SettingChange.objects.create(
            author=actor,
            kind=_Kind.TARIFF_CREATED,
            tariff_id=written.tariff.pk,
            old_value=written.previous_amount,
            new_value=amount,
            reason=reason,
        )
    return written


@transaction.atomic
def withdraw_tariff(actor: User, tariff_id: int, *, reason: str) -> None:
    _check(actor)
    written = tariff_services.withdraw_tariff(tariff_id)
    if written.created:
        SettingChange.objects.create(
            author=actor,
            kind=_Kind.TARIFF_WITHDRAWN,
            tariff_id=tariff_id,
            old_value=written.previous_amount,
            reason=reason,
        )


@transaction.atomic
def set_duration(actor: User, key: str, days: int, *, reason: str) -> None:
    _check(actor)
    if key not in parameters.DEFINITIONS:
        raise ContentNotFoundError()
    changed = parameters.set_days(key, days)
    if changed is not None:
        SettingChange.objects.create(
            author=actor,
            kind=_Kind.DURATION_CHANGED,
            key=key,
            old_value=changed[0],
            new_value=changed[1],
            reason=reason,
        )


def changes(kind: str | None = None) -> QuerySet[SettingChange]:
    rows = SettingChange.objects.all()
    return rows if kind is None else rows.filter(kind=kind)
