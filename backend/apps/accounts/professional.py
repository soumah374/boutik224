"""Passage d'un client en professionnel à la création de sa vitrine (BE-068), sans validation.

Exception à BE-067 : ce changement de rôle, demandé par la personne, ne révoque aucun appareil.
Verrou : son compte seul, avant toute écriture (ordre général : comptes d'abord).
"""

from __future__ import annotations

import enum

from apps.core import journal

from .models import User


class Refusal(enum.StrEnum):
    DELETED = "deleted"
    SUSPENDED = "suspended"
    TEAM = "team"
    AMBASSADOR = "ambassador"
    REMOVED_BY_ADMIN = "removed_by_admin"


def lock_shop_creator(user_id: int) -> tuple[User, Refusal | None]:
    """Compte verrouillé et relu en base, avec le motif qui lui interdit d'ouvrir une vitrine
    (None : permis). Dans une transaction."""
    user = User.objects.select_for_update(no_key=True).get(pk=user_id)
    return user, _refusal(user)


def _refusal(user: User) -> Refusal | None:
    if user.is_anonymized:
        return Refusal.DELETED
    if not user.is_active:
        return Refusal.SUSPENDED
    if user.is_staff or user.is_superuser or user.role in User.STAFF_ROLES:
        return Refusal.TEAM
    if user.role == User.Role.AMBASSADOR:
        return Refusal.AMBASSADOR
    if user.role == User.Role.CLIENT and _removed_by_admin(user.pk):
        return Refusal.REMOVED_BY_ADMIN
    return None


def _removed_by_admin(user_id: int) -> bool:
    """Le dernier choix d'un administrateur sur ce compte a-t-il été « professionnel -> client » ?
    La personne ne le défait pas elle-même."""
    last = journal.last_details(
        journal.Action.ACCOUNT_ROLE_CHANGED, target_type="account", target_id=user_id
    )
    return last.get("from") == User.Role.PRO and last.get("to") == User.Role.CLIENT


def make_professional(user: User) -> None:
    """`user` : rendu par `lock_shop_creator` sans motif de refus, dans la même transaction.
    Sans effet sur un professionnel."""
    if user.role != User.Role.CLIENT:
        return
    previous = str(user.role)
    user.role = User.Role.PRO
    user.save(update_fields=["role"])
    journal.record(
        user.pk,
        journal.Action.ACCOUNT_BECAME_PRO,
        target_type="account",
        target_id=user.pk,
        details={"from": previous, "to": str(user.role)},
    )
