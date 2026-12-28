"""apps.accounts.selectors : lectures."""

from django.db.models import QuerySet

from .models import Device, User


def devices_of(user: User) -> QuerySet[Device]:
    """Appareils de l'utilisateur, du plus récent au plus ancien (révoqués compris)."""
    return Device.objects.filter(user=user).order_by("-id")


def live_device_pks(user_id: int) -> QuerySet[Device, int]:
    """Appareils encore connectés d'un compte actif (sous-requête)."""
    return Device.objects.filter(
        user_id=user_id, user__is_active=True, revoked_at__isnull=True
    ).values_list("pk", flat=True)


def lock_live_session(user_id: int, device_pk: int) -> bool:
    """Verrouille le compte puis l'appareil ; faux si la session n'est plus valable.

    À appeler dans une transaction : ni suppression du compte ni déconnexion ne passent avant
    sa fin (même ordre de verrous que `anonymize_account` : compte, puis appareil).
    """
    account = User.objects.select_for_update(no_key=True).filter(pk=user_id, is_active=True)
    device = Device.objects.select_for_update().filter(
        pk=device_pk, user_id=user_id, revoked_at__isnull=True
    )
    return bool(account.values_list("pk")) and bool(device.values_list("pk"))
