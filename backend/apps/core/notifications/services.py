"""Écritures des notifications. Jamais de jeton ni de numéro dans les journaux."""

from __future__ import annotations

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.views.decorators.debug import sensitive_variables

from apps.accounts import selectors as account_selectors
from apps.core.crypto import DecryptionError, blind_index
from apps.core.outbox import publish_event

from . import templates
from .models import DeviceToken, Notification, NotificationTransitionError

__all__ = [
    "NotificationTransitionError",
    "erase_account",
    "forget_device",
    "notify",
    "register_token",
]

REQUESTED_EVENT = "notification.requested"
MAX_DEDUP_KEY_LENGTH = 150
MAX_CONTEXT_TEXT_LENGTH = 100


def notify(user_id: int, template: str, context: dict[str, int | str], dedup_key: str) -> bool:
    """Demande une notification ; l'envoi se fait en arrière-plan.

    Vrai si la demande est nouvelle. La clé (identifiants seulement) rend l'appel rejouable :
    une seule notification par compte et par clé, garanti en base. Compte inconnu, désactivé
    ou supprimé : rien n'est écrit. Consentement et canal sont décidés à l'envoi.
    `ValueError` : modèle, paramètres ou clé erronés (erreur de l'appelant).
    """
    model = templates.TEMPLATES.get(template)
    if model is None or set(context) != model.params:
        raise ValueError(f"Modèle ou paramètres de notification inconnus : {template}")
    for value in context.values():
        if not isinstance(value, int | str) or len(str(value)) > MAX_CONTEXT_TEXT_LENGTH:
            raise ValueError("Paramètre de notification invalide.")
    if not 0 < len(dedup_key) <= MAX_DEDUP_KEY_LENGTH:
        raise ValueError("Clé de déduplication vide ou trop longue.")
    if account_selectors.notification_recipient(user_id) is None:
        return False
    with transaction.atomic():
        row, created = Notification.objects.get_or_create(
            user_id=user_id,
            dedup_key=dedup_key,
            defaults={"template": template, "category": model.category, "context": context},
        )
        if created:
            publish_event(REQUESTED_EVENT, {"version": 1, "notification_id": row.pk})
    return created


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


def rebuild_token_hashes(*, dry_run: bool) -> tuple[int, int]:
    """Après un changement de BLIND_INDEX_KEY ; renvoie (empreintes à corriger, jetons illisibles).

    Sans cela, un jeton réenregistré aurait deux lignes, donc deux comptes. Un doublon déjà
    créé ne garde que l'enregistrement le plus récent. Rejouable.
    """
    changed = unreadable = 0
    for pk in list(DeviceToken.objects.order_by("pk").values_list("pk", flat=True)):
        try:
            try:
                changed += _rebuild_token_hash(pk, dry_run=dry_run)
            except IntegrityError:  # jeton réenregistré entre-temps : visible au second passage
                changed += _rebuild_token_hash(pk, dry_run=dry_run)
        except DecryptionError:
            unreadable += 1
    return changed, unreadable


def _rebuild_token_hash(pk: int, *, dry_run: bool) -> bool:
    with transaction.atomic():
        row = DeviceToken.objects.select_for_update().filter(pk=pk).first()
        if row is None or row.token_hash == (token_hash := blind_index(row.token)):
            return False
        if dry_run:
            return True
        twin = _twin_of(row, token_hash)
        if twin and (twin.registered_at, twin.pk) > (row.registered_at, row.pk):
            row.delete()
            return True
        if twin:
            twin.delete()
        DeviceToken.objects.filter(pk=pk).update(token_hash=token_hash)
    return True


def _twin_of(row: DeviceToken, token_hash: str) -> DeviceToken | None:
    """Le même jeton, déjà enregistré avec la nouvelle clé."""
    rows = DeviceToken.objects.select_for_update().exclude(pk=row.pk)
    return rows.filter(token_hash=token_hash).first()


def erase_account(user_id: int) -> None:
    """Suppression du compte : jetons et historique disparaissent. Rejouable."""
    DeviceToken.objects.filter(user_id=user_id).delete()
    Notification.objects.filter(user_id=user_id).delete()
