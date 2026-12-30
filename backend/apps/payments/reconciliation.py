"""Rapprochement quotidien avec le relevé d'un opérateur (BE-049).

Le vrai format des relevés n'est pas connu : fichier CSV avec les colonnes `reference`, `amount` et,
si besoin, `status`. Les autres colonnes, qui peuvent contenir un numéro, ne sont pas lues. Rien
n'est corrigé automatiquement : les écarts sont listés pour l'équipe.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from django.db import IntegrityError, transaction

from .models import PaymentOrder, StatementImport, StatementLine
from .services import is_reference

_AMOUNT = re.compile(r"([0-9]{1,18})(?:\.0{1,4})?")
_PAID = frozenset({"SUCCESS", "SUCCESSFUL", "PAID"})
_UNPAID = frozenset({"FAILED", "PENDING", "INITIATED", "EXPIRED", "REJECTED", "CANCELLED"})


class StatementError(Exception):
    """Relevé illisible ; le message ne cite que le numéro de ligne."""


@dataclass(frozen=True)
class Gap:
    kind: str
    order_id: int | None
    reference: str
    expected: int | None  # montant de la commande
    found: int | None  # montant du relevé


def _rows(text: str) -> Iterator[tuple[str, int]]:
    text = text.removeprefix("\ufeff")
    header = text.split("\n", 1)[0]
    reader = csv.DictReader(io.StringIO(text), delimiter=";" if ";" in header else ",")
    names = {name.strip().lower(): name for name in reader.fieldnames or [] if name}
    if not {"reference", "amount"} <= set(names):
        raise StatementError("Colonnes attendues : reference, amount (et status).")
    for number, row in enumerate(reader, start=2):
        status = names.get("status")
        state = (row[status] or "").strip().upper() if status else "PAID"
        if state in _UNPAID:
            continue
        if state not in _PAID:  # l'ignorer cacherait un débit
            raise StatementError(f"Ligne {number} : statut inconnu.")
        reference = (row[names["reference"]] or "").strip()
        amount = _AMOUNT.fullmatch((row[names["amount"]] or "").strip())
        if not is_reference(reference) or amount is None:
            raise StatementError(f"Ligne {number} illisible.")
        yield reference, int(amount[1])


def import_statement(operator: str, day: date, text: str) -> StatementImport:
    """Enregistre le relevé d'un jour ; un nouvel import du même jour remplace le précédent."""
    lines: dict[str, int] = {}
    try:
        for reference, amount in _rows(text):
            if reference in lines:
                raise StatementError("Une référence figure deux fois.")
            lines[reference] = amount
    except csv.Error:
        raise StatementError("Fichier CSV illisible.") from None
    try:
        return _save(operator, day, lines)
    except IntegrityError:
        raise StatementError("Ce relevé est déjà en cours d'import. Recommencez.") from None


def _save(operator: str, day: date, lines: dict[str, int]) -> StatementImport:
    with transaction.atomic():
        StatementImport.objects.filter(operator=operator, day=day).delete()
        statement = StatementImport.objects.create(operator=operator, day=day)
        StatementLine.objects.bulk_create(
            StatementLine(statement=statement, reference=reference, amount=amount)
            for reference, amount in lines.items()
        )
    return statement


def has_statement(operator: str, day: date) -> bool:
    return StatementImport.objects.filter(operator=operator, day=day).exists()


def gaps(operator: str, day: date) -> list[Gap]:
    """Écarts du jour, d'après l'état ACTUEL des commandes et tous les relevés importés : un
    paiement confirmé chez nous un autre jour que chez l'opérateur n'est pas un écart."""
    lines = dict(
        StatementLine.objects.filter(statement__operator=operator, statement__day=day).values_list(
            "reference", "amount"
        )
    )
    paid = PaymentOrder.objects.filter(operator=operator, status__in=PaymentOrder.PAID_STATES)
    known = {
        reference: (pk, amount)
        for pk, reference, amount in paid.filter(provider_reference__in=lines).values_list(
            "pk", "provider_reference", "amount"
        )
    }
    found = []
    for reference, amount in lines.items():
        if reference not in known:
            found.append(Gap("unknown_payment", None, reference, None, amount))
        elif known[reference][1] != amount:
            pk, expected = known[reference]
            found.append(Gap("amount_mismatch", pk, reference, expected, amount))
    start = datetime.combine(day, time.min, tzinfo=UTC)  # Conakry est à UTC+0
    ours = paid.filter(paid_at__gte=start, paid_at__lt=start + timedelta(days=1))
    listed = StatementLine.objects.filter(statement__operator=operator).values("reference")
    for pk, reference, amount in ours.exclude(provider_reference__in=listed).values_list(
        "pk", "provider_reference", "amount"
    ):
        found.append(Gap("not_in_statement", pk, reference, amount, None))
    return sorted(found, key=lambda gap: (gap.kind, gap.reference))
