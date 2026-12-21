"""apps.accounts.selectors : lectures."""

from django.db.models import QuerySet

from .models import Device, User


def devices_of(user: User) -> QuerySet[Device]:
    """Appareils de l'utilisateur, du plus récent au plus ancien (révoqués compris)."""
    return Device.objects.filter(user=user).order_by("-id")
