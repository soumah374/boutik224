"""Lectures de la fidélité."""

from typing import Any

from .models import Card, Program, ProgramVersion


def active_terms(shop_id: int) -> ProgramVersion | None:
    """Conditions en vigueur du programme actif de la vitrine."""
    return (
        ProgramVersion.objects.filter(
            program__shop_id=shop_id, program__status=Program.Status.ACTIVE
        )
        .select_related("program")
        .order_by("-number")
        .first()
    )


def latest_version(program_id: int) -> ProgramVersion:
    return ProgramVersion.objects.filter(program_id=program_id).latest("number")


def find_card(shop_id: int, **identity: Any) -> Card | None:
    return Card.objects.filter(shop_id=shop_id, **identity).select_related("version").first()
