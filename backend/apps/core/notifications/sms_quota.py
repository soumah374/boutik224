"""Quota des SMS de solde (décision du 2026-12-30) : un par numéro et par jour de Conakry (UTC),
et un plafond pour tous. Refus si Redis tombe : chaque SMS coûte."""

import logging

import redis
from django.conf import settings
from django.utils import timezone

from apps.core.crypto import blind_index
from apps.core.rate_limit import hit

logger = logging.getLogger(__name__)

# Le jour est dans la clé ; la durée ne sert qu'à l'effacer.
KEY_TTL = 2 * 86_400


def allow_balance_sms(phone: str) -> bool:
    prefix = f"notification:balance-sms:{timezone.now():%Y%m%d}"
    try:
        if not hit(f"{prefix}:phone:{blind_index(phone)}", limit=1, window_seconds=KEY_TTL).allowed:
            return False
        limit = int(settings.BALANCE_SMS_DAILY_LIMIT)
        total = hit(f"{prefix}:total", limit=limit, window_seconds=KEY_TTL)
    except redis.RedisError:
        logger.error("balance_sms_quota_unavailable")
        return False
    if total.count == limit + 1:  # une seule alerte par jour
        logger.warning("balance_sms_daily_limit_reached")
    return total.allowed
