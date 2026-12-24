"""Ferme et vide les vitrines des comptes anonymisés avant BE-015-a. Rejouable.

Commande plutôt que migration de données : l'effacement est irréversible, son lancement est une
décision (après sauvegarde et essai à blanc), il ne doit ni ralentir un déploiement ni tenir une
longue transaction, et il doit pouvoir être relancé après un échec.
"""

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.shops import selectors, services

DEFAULT_BATCH_SIZE = 100


class Command(BaseCommand):
    help = "Ferme et vide les vitrines des comptes supprimés restées remplies (irréversible)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--dry-run", action="store_true", help="Compte sans rien modifier (essai à blanc)."
        )
        parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)

    def handle(self, *args: Any, **options: Any) -> None:
        if options["batch_size"] < 1:
            raise CommandError("--batch-size doit être un entier positif.")
        if options["dry_run"]:
            count = selectors.shops_left_to_erase().count()
            self.stdout.write(f"Essai à blanc : {count} vitrine(s) à effacer, rien n'est modifié.")
            return
        report = services.erase_leftover_shops(options["batch_size"])
        self.stdout.write(f"{report.erased} vitrine(s) effacée(s), {report.failed} échec(s).")
        if report.failed:
            raise CommandError(
                f"{report.failed} échec(s) : voir les journaux, puis relancer la commande."
            )
