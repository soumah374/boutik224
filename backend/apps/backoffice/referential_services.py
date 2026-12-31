"""Gestion des référentiels par l'administrateur (BE-062, F-100).

L'écriture se fait dans `referentials` ; la trace est écrite dans la même transaction, seulement
si quelque chose a changé (une demande rejouée n'écrit rien).
"""

from typing import Any

from django.db import transaction
from django.db.models import QuerySet

from apps.accounts.models import User
from apps.referentials import write_services

from .errors import SettingsForbiddenError
from .models import ReferentialChange
from .settings_services import is_administrator

_Action = ReferentialChange.Action


def _check(actor: User) -> None:
    if not is_administrator(actor):
        raise SettingsForbiddenError()


def _trace(actor: User, kind: str, action: str, write: write_services.Write) -> None:
    if write.changed:
        ReferentialChange.objects.create(
            author=actor,
            kind=kind,
            action=action,
            code=write.item.code,
            before=write.before,
            after=write.after,
        )


@transaction.atomic
def create(actor: User, kind: str, **fields: Any) -> write_services.Write:
    _check(actor)
    write = write_services.create(kind, **fields)
    _trace(actor, kind, _Action.CREATED, write)
    return write


@transaction.atomic
def update(actor: User, kind: str, code: str, **fields: Any) -> write_services.Write:
    _check(actor)
    write = write_services.update(kind, code, **fields)
    _trace(actor, kind, _Action.UPDATED, write)
    return write


@transaction.atomic
def set_active(actor: User, kind: str, code: str, active: bool) -> write_services.Write:
    """Désactive ou réactive ; l'élément reste en base et ses usages restent intacts."""
    _check(actor)
    write = write_services.update(kind, code, is_active=active)
    _trace(actor, kind, _Action.REACTIVATED if active else _Action.DEACTIVATED, write)
    return write


@transaction.atomic
def delete(actor: User, kind: str, code: str) -> None:
    _check(actor)
    _trace(actor, kind, _Action.DELETED, write_services.delete(kind, code))


def changes(kind: str | None = None, code: str | None = None) -> QuerySet[ReferentialChange]:
    rows = ReferentialChange.objects.all()
    if kind is not None:
        rows = rows.filter(kind=kind)
    return rows if code is None else rows.filter(code=code)
