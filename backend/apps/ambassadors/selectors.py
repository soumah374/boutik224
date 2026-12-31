"""Lectures des ambassadeurs."""

from __future__ import annotations

from datetime import date, datetime

from django.db.models import QuerySet

from .models import (
    CODE_LENGTH,
    AmbassadorProfile,
    Commission,
    CommissionRate,
    FieldVisit,
    Registration,
)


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
    rows = Registration.objects.select_for_update(of=("self",)).select_related("ambassador")
    return rows.filter(shop_id=shop_id).first()


def rate_at(moment: datetime) -> CommissionRate | None:
    """Barème en vigueur à cette date : le dernier entré en effet."""
    return (
        CommissionRate.objects.filter(effective_from__lte=moment)
        .order_by("-effective_from")
        .first()
    )


def first_visit(shop_id: int, visitor_id: int) -> datetime | None:
    visits = FieldVisit.objects.filter(shop_id=shop_id, visitor_id=visitor_id)
    return visits.order_by("visited_at").values_list("visited_at", flat=True).first()


def visit_on(shop_id: int, visitor_id: int, day: date) -> FieldVisit | None:
    return FieldVisit.objects.filter(shop_id=shop_id, visitor_id=visitor_id, visited_on=day).first()


def profile_of(user_id: int) -> AmbassadorProfile | None:
    return AmbassadorProfile.objects.filter(user_id=user_id).first()


def registration_of(ambassador_id: int, registration_id: int) -> Registration | None:
    return Registration.objects.filter(ambassador_id=ambassador_id, pk=registration_id).first()


def registrations_of(ambassador_id: int) -> QuerySet[Registration]:
    return Registration.objects.filter(ambassador_id=ambassador_id).select_related("commission")


def commissions_of(ambassador_id: int) -> QuerySet[Commission]:
    return Commission.objects.filter(registration__ambassador_id=ambassador_id)
