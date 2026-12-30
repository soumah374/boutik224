"""Importe le relevé d'un opérateur pour un jour et liste les écarts."""

from datetime import date
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.payments import reconciliation
from apps.payments.models import Operator


class Command(BaseCommand):
    help = "Compare un relevé CSV (reference, amount, status) aux commandes payées."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("file", help="Fichier CSV en UTF-8.")
        parser.add_argument("--operator", required=True, choices=Operator.values)
        parser.add_argument("--day", required=True, help="Jour du relevé, AAAA-MM-JJ.")

    def handle(self, *args: Any, **options: Any) -> None:
        operator = options["operator"]
        try:
            day = date.fromisoformat(options["day"])
            text = Path(options["file"]).read_text(encoding="utf-8")
            reconciliation.import_statement(operator, day, text)
        except reconciliation.StatementError as exc:
            raise CommandError(str(exc)) from None
        except (OSError, ValueError):
            raise CommandError("Jour ou fichier illisible.") from None
        found = reconciliation.gaps(operator, day)
        for gap in found:
            self.stdout.write(
                f"{gap.kind} commande={gap.order_id or '-'} référence={gap.reference} "
                f"attendu={'-' if gap.expected is None else gap.expected} "
                f"relevé={'-' if gap.found is None else gap.found}"
            )
        self.stdout.write(f"{len(found)} écart(s).")
