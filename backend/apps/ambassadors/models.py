"""Ambassadeurs et inscription assistée (F-03, F-102).

L'ambassadeur n'a aucun pouvoir sur le compte du professionnel : le seul lien est le code que le
professionnel saisit lui-même, connecté avec son propre numéro (voir docs/handoffs/BE-064.md).
"""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone

# Sans 0/O, 1/I/L : le code se dicte et se recopie.
CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
CODE_LENGTH = 6


class AmbassadorProfile(models.Model):
    # PROTECT : le compte est anonymisé, jamais supprimé ; les pièces comptables restent.
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="ambassador_profile"
    )
    code = models.CharField(max_length=CODE_LENGTH, unique=True, editable=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now)

    def __str__(self) -> str:
        return f"Ambassadeur {self.pk}"


class Registration(models.Model):
    """Inscription assistée : une vitrine n'a qu'un ambassadeur, garanti par la base."""

    ambassador = models.ForeignKey(
        AmbassadorProfile, on_delete=models.PROTECT, related_name="registrations"
    )
    shop = models.OneToOneField(
        "shops.Shop", on_delete=models.PROTECT, related_name="ambassador_registration"
    )
    attached_at = models.DateTimeField(default=timezone.now)

    class Meta:
        indexes = [models.Index(fields=["ambassador", "-id"], name="registration_amb_idx")]

    def __str__(self) -> str:
        return f"Inscription {self.pk}"
