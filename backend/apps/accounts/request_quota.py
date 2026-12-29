"""Quotas de POST /auth/otp/ sur un numéro (BE-012-c), du plus étroit au plus large.

  otp:quota:phone-ip:<phone_hash>:<ip>       une adresse sur un numéro, par quart d'heure
  otp:quota:phone-ip-day:<phone_hash>:<ip>   une adresse sur un numéro, par jour
  otp:quota:phone:<phone_hash>               un numéro, toutes adresses, par quart d'heure
  otp:quota:phone-day:<phone_hash>           un numéro, toutes adresses, par jour

Les deux premiers empêchent un tiers d'épuiser seul les deux derniers : le titulaire garde les
siens depuis sa propre adresse. Le plafond journalier borne la force brute et le coût en SMS.
Numéro et IP n'apparaissent que sous forme d'empreinte HMAC.
"""

from __future__ import annotations

from dataclasses import dataclass

from django.conf import settings

from apps.core.client_ip import ip_bucket
from apps.core.crypto import blind_index

DAY_SECONDS = 86_400


@dataclass(frozen=True)
class Quota:
    key: str
    limit: int
    window_seconds: int
    scope: str  # étiquette de métrique


def number_quotas(phone_hash: str, client_ip: str) -> list[Quota]:
    address = blind_index(ip_bucket(client_ip))
    window = int(settings.OTP_PHONE_WINDOW_SECONDS)
    return [
        Quota(
            f"otp:quota:phone-ip:{phone_hash}:{address}",
            int(settings.OTP_PHONE_IP_LIMIT),
            window,
            "otp_phone_ip",
        ),
        Quota(
            f"otp:quota:phone-ip-day:{phone_hash}:{address}",
            int(settings.OTP_PHONE_IP_DAILY_LIMIT),
            DAY_SECONDS,
            "otp_phone_ip_daily",
        ),
        Quota(
            f"otp:quota:phone:{phone_hash}", int(settings.OTP_PHONE_LIMIT), window, "otp_phone"
        ),
        Quota(
            f"otp:quota:phone-day:{phone_hash}",
            int(settings.OTP_PHONE_DAILY_LIMIT),
            DAY_SECONDS,
            "otp_phone_daily",
        ),
    ]
