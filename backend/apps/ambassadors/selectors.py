"""Lectures des ambassadeurs."""

from __future__ import annotations

from .models import CODE_LENGTH, AmbassadorProfile, Registration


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
