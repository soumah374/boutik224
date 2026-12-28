"""Lectures publiques des notifications (utilisables par les autres modules)."""

from apps.accounts import selectors as account_selectors

from .models import DeviceToken


def has_push_token(user_id: int) -> bool:
    """Ce compte a-t-il un jeton push sur un appareil encore connecté ? (BE-043)"""
    return DeviceToken.objects.filter(
        user_id=user_id, device_pk__in=account_selectors.live_device_pks(user_id)
    ).exists()


def usable_tokens(user_id: int) -> list[DeviceToken]:
    """Jetons des appareils encore connectés."""
    return list(
        DeviceToken.objects.filter(
            user_id=user_id, device_pk__in=account_selectors.live_device_pks(user_id)
        ).order_by("-registered_at", "-id")
    )
