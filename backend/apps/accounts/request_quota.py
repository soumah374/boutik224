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
from apps.core.rate_limit import hit, refund
from apps.core.redis_client import get_redis

DAY_SECONDS = 86_400


@dataclass(frozen=True)
class Quota:
    key: str
    limit: int
    window_seconds: int
    scope: str  # étiquette de métrique


def address_hash(client_ip: str) -> str:
    return blind_index(ip_bucket(client_ip))


def number_quotas(phone_hash: str, address: str) -> list[Quota]:
    """`address` : empreinte rendue par `address_hash`."""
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
        Quota(f"otp:quota:phone:{phone_hash}", int(settings.OTP_PHONE_LIMIT), window, "otp_phone"),
        Quota(
            f"otp:quota:phone-day:{phone_hash}",
            int(settings.OTP_PHONE_DAILY_LIMIT),
            DAY_SECONDS,
            "otp_phone_daily",
        ),
    ]


def refund_day(phone_hash: str, address: str, challenge_id: str) -> None:
    """Rend au numéro sa part de la journée quand le code n'a pas pu être envoyé : une panne de la
    plateforme ne doit pas bloquer le titulaire jusqu'au lendemain. Une seule fois par demande.

    À appeler après la suppression du code : plus rien n'est à deviner. Les quotas du quart
    d'heure restent comptés, ce qui borne les envois si le fournisseur a menti sur son échec.
    """
    marker = f"otp:refunded:{blind_index(challenge_id)}"
    if not get_redis().set(marker, 1, nx=True, ex=DAY_SECONDS):
        return
    # Un fournisseur dégradé peut livrer le SMS puis signaler un échec : sans plafond, plus rien ne
    # bornerait les codes d'un numéro sur la journée. Au pire, ils doublent.
    refunds = hit(
        f"otp:refunds:{phone_hash}",
        limit=int(settings.OTP_PHONE_DAILY_LIMIT),
        window_seconds=DAY_SECONDS,
    )
    if not refunds.allowed:
        return
    for quota in number_quotas(phone_hash, address):
        if quota.window_seconds == DAY_SECONDS:
            refund(quota.key, window_seconds=DAY_SECONDS)
