"""Squelette (phase rouge)."""

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Reprend les médias en échec pour erreur de stockage."

    def handle(self, *args: object, **options: object) -> None:
        return None
