"""Lectures des ambassadeurs."""

from __future__ import annotations

from datetime import datetime

from .models import CODE_LENGTH, AmbassadorProfile, CommissionRate, Registration


def usable_ambassador(code: str) -> AmbassadorProfile | None:
    """Profil actif d'un compte actif, verrouillé (une désactivation concurrente attend)."""
    if len(code) != CODE_LENGTH:
        return None
    return (
        AmbassadorProfile.objects.select_for_update(of=("self",))
        .filter(
            code=code,
            is_active=True,
            user__is_active=True,
            user__anonymized_at__isnull=True,
        )
        .first()
    )


def registration_of_shop(shop_id: int) -> Registration | None:
    return Registration.objects.select_related("ambassador").filter(shop_id=shop_id).first()


def locked_registration_of_shop(shop_id: int) -> Registration | None:
    return Registration.objects.select_for_update().filter(shop_id=shop_id).first()


def rate_at(moment: datetime) -> CommissionRate | None:
    """Barème en vigueur à cette date : le dernier entré en effet."""
    return (
        CommissionRate.objects.filter(effective_from__lte=moment)
        .order_by("-effective_from")
        .first()
    )
