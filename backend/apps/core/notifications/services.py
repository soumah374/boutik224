"""Écritures des notifications. Jamais de jeton ni de numéro dans les journaux."""

from __future__ import annotations

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from apps.accounts import selectors as account_selectors
from apps.core.crypto import blind_index

from .models import DeviceToken


@sensitive_variables("token")
def register_token(user_id: int, device_pk: int, token: str) -> bool:
    """Rattache `token` à la session courante ; faux si elle n'est plus valable.

    Un jeton déjà connu change de compte (dernier enregistrement) ; au-delà de la borne par
    compte, les plus anciens sont retirés.
    """
    token_hash = blind_index(token)
    with transaction.atomic():
        if not account_selectors.lock_live_session(user_id, device_pk):
            return False
        DeviceToken.objects.filter(device_pk=device_pk).exclude(token_hash=token_hash).delete()
        row = DeviceToken(
            user_id=user_id,
            device_pk=device_pk,
            token=token,
            token_hash=token_hash,
            registered_at=timezone.now(),
        )
        DeviceToken.objects.bulk_create(
            [row],
            update_conflicts=True,
            unique_fields=["token_hash"],
            update_fields=["user", "device_pk", "token", "registered_at"],
        )
        mine = DeviceToken.objects.filter(user_id=user_id).order_by("-registered_at", "-id")
        excess = list(mine.values_list("pk", flat=True)[settings.PUSH_MAX_TOKENS_PER_USER :])
        DeviceToken.objects.filter(pk__in=excess).delete()
    return True


def forget_device(device_pk: int) -> None:
    DeviceToken.objects.filter(device_pk=device_pk).delete()


def erase_account(user_id: int) -> None:
    """Suppression du compte : ses jetons disparaissent. Rejouable."""
    DeviceToken.objects.filter(user_id=user_id).delete()
