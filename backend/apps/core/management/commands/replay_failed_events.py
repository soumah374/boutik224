"""Rejoue les événements dont un handler est en échec définitif."""

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.core.models import FailedEvent
from apps.core.services import replay_failed_events


class Command(BaseCommand):
    help = "Rejoue les handlers en échec définitif (--all ou --event-id <uuid>)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--all", action="store_true", help="Tous les échecs définitifs.")
        parser.add_argument("--event-id", help="Identifiant d'un événement.")

    def handle(self, *args: Any, **options: Any) -> None:
        if not options["all"] and not options["event_id"]:
            raise CommandError("Précisez --all ou --event-id.")
        failures = FailedEvent.objects.filter(status=FailedEvent.Status.FAILED)
        if options["event_id"]:
            failures = failures.filter(event_id=options["event_id"])
        replayed, unscheduled = replay_failed_events(failures)
        self.stdout.write(f"{replayed} événement(s) rejoué(s).")
        if unscheduled:
            raise CommandError(f"{unscheduled} rejeu(x) non planifié(s) : broker indisponible.")
