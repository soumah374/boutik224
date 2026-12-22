"""Régénère les miniatures des médias « prêts » depuis leur copie maîtresse privée."""

import uuid

from django.core.management.base import BaseCommand, CommandError, CommandParser

from apps.listings import services
from apps.listings.models import VARIANT_WIDTHS, Media


class Command(BaseCommand):
    help = (
        "Régénère les miniatures (tailles par défaut ou --width) depuis la copie maîtresse. "
        "Idempotent ; --media-id limite à un média."
    )

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--media-id", help="UUID d'un seul média.")
        parser.add_argument(
            "--width",
            type=int,
            action="append",
            help="Largeur en pixels (répétable). Défaut : 200, 600 et 1200.",
        )

    def handle(self, *args: object, **options: object) -> None:
        raw_widths = options["width"]
        widths = tuple(raw_widths) if isinstance(raw_widths, list) else VARIANT_WIDTHS
        media = Media.objects.filter(status=Media.Status.READY)
        if options["media_id"]:
            try:
                media = media.filter(pk=uuid.UUID(str(options["media_id"])))
            except ValueError:
                raise CommandError("--media-id doit être un UUID.") from None
        done = skipped = 0
        for media_id in media.values_list("pk", flat=True).iterator():
            if services.regenerate_variants(media_id, widths):
                done += 1
            else:
                skipped += 1
        self.stdout.write(f"{done} média(s) régénéré(s), {skipped} ignoré(s).")
