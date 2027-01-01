"""Quotas propres à l'e-mail (BE-014-a). Toujours SILENCIEUX et JAMAIS rendus.

Deux familles, qui ne doivent pas se confondre :

1. Compteurs PARTAGÉS avec d'autres demandes du même appelant (adresse IP, total). Pour une
   demande de connexion `email` ou `both`, ils sont comptés dans la requête HTTP, AVANT toute
   lecture du compte (`admit_login`) : le nombre d'envois qu'il reste à un appelant ne dépend
   donc ni du numéro visé ni de son adresse. Les envois du parcours « mon adresse » ont les leurs
   (`email:quota:account-*`).
2. Compteurs d'une BOÎTE, connus seulement après la lecture du compte. Ils ne changent que ce que
   reçoit cette boîte (ou le numéro de son titulaire, en repli) et ne touchent à aucun autre.

  email:quota:login-ip:<ip>             demandes de connexion par e-mail d'une IP, par heure
  email:quota:login-ip-day:<ip>         les mêmes, par jour : une IP n'épuise pas le total
  email:quota:global                    toutes les demandes de connexion par e-mail, par jour
  email:quota:account-ip:<ip>           parcours « mon adresse », par IP et par heure
  email:quota:account-global            parcours « mon adresse », par jour
  email:quota:box:<boîte>               codes vers une adresse VÉRIFIÉE (connexion, confirmation)
  email:quota:box-ip:<boîte>:<ip>       la part d'une IP : à elle seule, elle n'épuise pas la boîte
  email:quota:box-link:<boîte>          codes vers une adresse pas encore vérifiée, celle que
                                        n'importe quel titulaire de compte peut désigner

Redis indisponible : l'erreur est propagée, rien ne part (échec fermé).
"""

from __future__ import annotations

import logging

from django.conf import settings

from apps.core.crypto import blind_index
from apps.core.rate_limit import hit
from apps.core.redis_client import get_redis

from . import metrics
from .email_address import normalize_email

logger = logging.getLogger(__name__)

HOUR_SECONDS = 3600
DAY_SECONDS = 86_400
_GMAIL_DOMAINS = frozenset({"gmail.com", "googlemail.com"})


def box_key(email: str) -> str:
    """La boîte réelle, pour ses quotas seulement : sans suffixe « +… » et, chez Gmail, sans
    points. L'adresse enregistrée, celle où l'on écrit et son unicité ne changent pas."""
    local, _, domain = normalize_email(email).lower().partition("@")
    local = local.partition("+")[0] or local
    if domain in _GMAIL_DOMAINS:
        local, domain = local.replace(".", "") or local, "gmail.com"
    return f"{local}@{domain}"


def _count(key: str, limit_setting: str, window_seconds: int, scope: str) -> bool:
    result = hit(key, limit=int(getattr(settings, limit_setting)), window_seconds=window_seconds)
    if result.allowed:
        return True
    metrics.QUOTA_REACHED.labels(scope=scope).inc()
    logger.warning("quota_reached", extra={"scope": scope})
    return False


def admit_login(ip_hash: str) -> bool:
    """Une demande de connexion par e-mail. Ne dépend que de l'appelant et du total."""
    return (
        _count(f"email:quota:login-ip:{ip_hash}", "EMAIL_IP_HOURLY_LIMIT", HOUR_SECONDS, "email_ip")
        and _count(
            f"email:quota:login-ip-day:{ip_hash}",
            "EMAIL_IP_DAILY_LIMIT",
            DAY_SECONDS,
            "email_ip_daily",
        )
        and _count("email:quota:global", "EMAIL_GLOBAL_DAILY_LIMIT", DAY_SECONDS, "email_global")
    )


def _admit_account(ip_hash: str) -> bool:
    return _count(
        f"email:quota:account-ip:{ip_hash}", "EMAIL_IP_HOURLY_LIMIT", HOUR_SECONDS, "email_ip"
    ) and _count(
        "email:quota:account-global",
        "EMAIL_ACCOUNT_GLOBAL_DAILY_LIMIT",
        DAY_SECONDS,
        "email_account_global",
    )


def _count_box(email: str, ip_hash: str, *, link: bool) -> bool:
    box = blind_index(f"email-box:{box_key(email)}")
    if link:
        return _count(
            f"email:quota:box-link:{box}",
            "EMAIL_LINK_ADDRESS_DAILY_LIMIT",
            DAY_SECONDS,
            "email_link_address",
        )
    return _count(
        f"email:quota:box-ip:{box}:{ip_hash}",
        "EMAIL_ADDRESS_IP_DAILY_LIMIT",
        DAY_SECONDS,
        "email_address_ip",
    ) and _count(
        f"email:quota:box:{box}", "EMAIL_ADDRESS_DAILY_LIMIT", DAY_SECONDS, "email_address"
    )


def _once(delivery_id: str) -> str | None:
    """Marqueur d'un message déjà admis ; None s'il l'a été : un nouvel essai ne recompte pas."""
    marker = f"email:allowed:{delivery_id}"
    return None if get_redis().exists(marker) else marker


def allow_box(email: str, ip_hash: str, delivery_id: str) -> bool:
    """Envoi d'un code de connexion, déjà admis par `admit_login`."""
    marker = _once(delivery_id)
    if marker is None:
        return True
    if not _count_box(email, ip_hash, link=False):
        return False
    get_redis().set(marker, 1, ex=int(settings.OTP_TTL_SECONDS))
    return True


def allow_account(email: str, ip_hash: str, delivery_id: str, *, link: bool) -> bool:
    """Envoi du parcours « mon adresse » ; `link` : vers une adresse pas encore vérifiée."""
    marker = _once(delivery_id)
    if marker is None:
        return True
    if not (_admit_account(ip_hash) and _count_box(email, ip_hash, link=link)):
        return False
    get_redis().set(marker, 1, ex=int(settings.OTP_TTL_SECONDS))
    return True
