"""Squelette (phase rouge) : sera implémenté dans le commit feat."""

from django.core.management.base import BaseCommand, CommandParser


class Command(BaseCommand):
    help = "Régénère les miniatures depuis la copie maîtresse."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--media-id")
        parser.add_argument("--width", type=int, action="append")

    def handle(self, *args: object, **options: object) -> None:
        return None
