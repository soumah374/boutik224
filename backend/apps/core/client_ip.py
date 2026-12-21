"""Adresse IP du client, sans faire confiance à `X-Forwarded-For` par défaut.

`X-Forwarded-For` est contrôlé par le client : chaque proxy y AJOUTE à droite l'adresse du pair
dont il a reçu la requête, mais tout ce qui est à gauche peut être forgé. On ne l'utilise donc
que derrière `settings.TRUSTED_PROXY_COUNT` proxies de confiance : le client est alors l'entrée
située à N positions de la droite (N = nombre de proxies), les entrées plus à gauche sont ignorées.
Par défaut (0), seule l'adresse TCP du pair (`REMOTE_ADDR`) est utilisée. Toute valeur
absente ou invalide retombe sur `REMOTE_ADDR`.
"""

from __future__ import annotations

import ipaddress

from django.conf import settings
from django.http import HttpRequest

IPV6_BUCKET_PREFIX = 64


def _parse(value: str) -> str | None:
    try:
        address = ipaddress.ip_address(value.strip())
    except ValueError:
        return None
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    return str(address)


def get_client_ip(request: HttpRequest) -> str:
    remote = str(request.META.get("REMOTE_ADDR", ""))
    fallback = _parse(remote) or remote
    proxies = int(settings.TRUSTED_PROXY_COUNT)
    if proxies <= 0:
        return fallback
    header = str(request.META.get("HTTP_X_FORWARDED_FOR", ""))
    entries = [entry for entry in header.split(",") if entry.strip()] if header else []
    if len(entries) < proxies:
        return fallback
    return _parse(entries[-proxies]) or fallback


def ip_bucket(ip: str) -> str:
    """Sujet de quota : l'adresse IPv4, ou le préfixe /64 d'une IPv6 (un abonné en détient 2^64)."""
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if isinstance(address, ipaddress.IPv6Address):
        return str(ipaddress.ip_network(f"{address}/{IPV6_BUCKET_PREFIX}", strict=False))
    return str(address)
