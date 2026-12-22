"""Rechiffre les champs chiffrés avec la clé principale de FIELD_ENCRYPTION_KEYS.

Procédure : voir `docs/handoffs/BE-010-a.md`. Idempotente, par lots, `--dry-run` disponible.
La sortie ne contient que des compteurs et des identifiants internes.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.accounts.key_rotation import DEFAULT_BATCH_SIZE, rotate_encrypted_fields


class Command(BaseCommand):
    help = "Rechiffre toutes les colonnes chiffrées avec la clé principale (rotation des clés)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--dry-run", action="store_true", help="Compte sans rien écrire.")
        parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)

    def handle(self, *args: Any, **options: Any) -> None:
        if options["batch_size"] < 1:
            raise CommandError("--batch-size doit être supérieur ou égal à 1.")
        dry_run = options["dry_run"]
        if dry_run:
            self.stdout.write("Mode simulation : aucune écriture.")
        unreadable = 0
        for report in rotate_encrypted_fields(dry_run=dry_run, batch_size=options["batch_size"]):
            label = "à rechiffrer" if dry_run else "rechiffrés"
            self.stdout.write(
                f"{report.label} - analysés : {report.scanned} ; {label} : {report.done} ; "
                f"déjà à jour : {report.up_to_date} ; illisibles : {len(report.unreadable_ids)}"
            )
            if report.unreadable_ids:
                ids = ", ".join(f"#{pk}" for pk in report.unreadable_ids[:50])
                self.stdout.write(f"  lignes illisibles (identifiants) : {ids}")
            unreadable += len(report.unreadable_ids)
        if unreadable:
            raise CommandError(
                f"{unreadable} ligne(s) illisible(s) avec les clés configurées : ne retirez "
                "AUCUNE ancienne clé avant de les avoir traitées."
            )
