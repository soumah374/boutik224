"""Reprend les médias en échec pour `storage_error` (panne ou configuration du stockage)."""

from django.core.management.base import BaseCommand

from apps.listings import services


class Command(BaseCommand):
    help = (
        "Relance le traitement des médias en échec pour erreur de stockage dont l'original "
        "existe encore (fenêtre MEDIA_RETRY_WINDOW_HOURS). Idempotent."
    )

    def handle(self, *args: object, **options: object) -> None:
        self.stdout.write(f"{services.retry_storage_failures()} média(s) relancé(s).")
