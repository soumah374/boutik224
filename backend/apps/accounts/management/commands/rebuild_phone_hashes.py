"""Recalcule les empreintes `User.phone_hash` après un changement de BLIND_INDEX_KEY.

L'ancienne clé (facultative) se fournit par la variable d'environnement OLD_BLIND_INDEX_KEY :
jamais en argument (visible dans `ps` et l'historique du shell), jamais journalisée.
Procédure : voir `docs/handoffs/BE-010-a.md`.
"""

from __future__ import annotations

import os
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.accounts.key_rotation import (
    DEFAULT_BATCH_SIZE,
    rebuild_email_hashes,
    rebuild_phone_hashes,
)
from apps.core.crypto import MIN_BLIND_INDEX_KEY_LENGTH
from apps.core.notifications import services as notification_services

OLD_KEY_ENV = "OLD_BLIND_INDEX_KEY"


class Command(BaseCommand):
    help = "Recalcule phone_hash avec la BLIND_INDEX_KEY courante (ancienne clé : variable d'env.)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--dry-run", action="store_true", help="Compte sans rien écrire.")
        parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)

    def handle(self, *args: Any, **options: Any) -> None:
        if options["batch_size"] < 1:
            raise CommandError("--batch-size doit être supérieur ou égal à 1.")
        old_key = os.environ.get(OLD_KEY_ENV) or None
        if old_key is not None and len(old_key) < MIN_BLIND_INDEX_KEY_LENGTH:
            raise CommandError(
                f"{OLD_KEY_ENV} doit contenir au moins {MIN_BLIND_INDEX_KEY_LENGTH} caractères."
            )
        dry_run = options["dry_run"]
        if dry_run:
            self.stdout.write("Mode simulation : aucune écriture.")
        report = rebuild_phone_hashes(
            dry_run=dry_run, batch_size=options["batch_size"], old_key=old_key
        )
        label = "à recalculer" if dry_run else "recalculées"
        self.stdout.write(
            f"{report.label} - analysées : {report.scanned} ; {label} : {report.done} ; "
            f"déjà à jour : {report.up_to_date} ; inattendues : {report.unexpected} ; "
            f"illisibles : {len(report.unreadable_ids)} ; collisions : {len(report.collision_ids)}"
        )
        tokens, unreadable_tokens = notification_services.rebuild_token_hashes(dry_run=dry_run)
        self.stdout.write(
            f"core.DeviceToken.token_hash - {label} : {tokens} ; illisibles : {unreadable_tokens}"
        )
        emails = rebuild_email_hashes(dry_run=dry_run, batch_size=options["batch_size"])
        self.stdout.write(
            f"{emails.label} - analysées : {emails.scanned} ; {label} : {emails.done} ; "
            f"déjà à jour : {emails.up_to_date} ; illisibles : {len(emails.unreadable_ids)} ; "
            f"collisions : {len(emails.collision_ids)}"
        )
        for title, ids in (
            ("adresses en collision (comptes)", emails.collision_ids),
            ("adresses illisibles (comptes)", emails.unreadable_ids),
            ("collisions (identifiants)", report.collision_ids),
            ("illisibles (identifiants)", report.unreadable_ids),
        ):
            if ids:
                self.stdout.write(f"  {title} : " + ", ".join(f"#{pk}" for pk in ids[:50]))
        if report.collision_ids or report.unreadable_ids:
            raise CommandError(
                f"{len(report.collision_ids)} collision(s) d'empreinte et "
                f"{len(report.unreadable_ids)} numéro(s) illisible(s) : à traiter à la main."
            )
        if emails.collision_ids or emails.unreadable_ids:
            raise CommandError(
                f"{len(emails.collision_ids)} collision(s) d'empreinte d'adresse et "
                f"{len(emails.unreadable_ids)} adresse(s) illisible(s) : à traiter à la main."
            )
        if unreadable_tokens:
            raise CommandError(
                f"{unreadable_tokens} jeton(s) push illisible(s) : clé de chiffrement manquante ?"
            )
