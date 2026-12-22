"""Garde-fou réseau de la suite de tests (BE-002-a).

Règle du projet : aucun appel réel à un service externe (SMS, Orange Money, MTN MoMo, WhatsApp,
FCM) dans les tests. `responses` n'agit que lorsqu'un test l'active ; ce module bloque donc au
niveau `socket` tout ce qui n'est pas local :

- résolution DNS : seuls `localhost`, les adresses IP littérales et les hôtes déclarés dans
  `DATABASE_URL` / `REDIS_URL` / `CELERY_BROKER_URL` (services du compose) sont autorisés ;
- connexion : seules les adresses de boucle locale ou privées (RFC 1918, liaison locale) et les
  sockets Unix sont autorisées. Une IP publique est refusée même sans DNS.

`responses` ne passe pas par `socket` : les appels simulés restent possibles.
"""

from __future__ import annotations

import ipaddress
import os
import socket
from typing import Any
from urllib.parse import urlsplit

_ENV_URLS = ("DATABASE_URL", "REDIS_URL", "CELERY_BROKER_URL")


class ExternalNetworkAccessError(Exception):
    """Un test a tenté une sortie réseau vers l'extérieur.

    Volontairement PAS une `OSError` : urllib3/requests la convertiraient en `ConnectionError`,
    que le code testé pourrait avaler.
    """

    def __init__(self, target: str) -> None:
        super().__init__(
            f"Accès réseau externe bloqué dans les tests : {target}. "
            "Simulez l'appel avec `responses` ou un faux client."
        )


def allowed_hosts() -> set[str]:
    hosts = {"localhost"}
    for name in _ENV_URLS:
        host = urlsplit(os.environ.get(name, "")).hostname
        if host:
            hosts.add(host)
    extra = os.environ.get("TEST_ALLOWED_HOSTS", "")
    hosts.update(h.strip() for h in extra.split(",") if h.strip())
    return hosts


def is_local_address(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address.split("%", 1)[0])
    except ValueError:
        return False
    return ip.is_loopback or ip.is_private or ip.is_link_local


def is_allowed_host(host: str | bytes | None) -> bool:
    if host is None or host == "":
        return True  # adresse « wildcard » (bind)
    name = host.decode() if isinstance(host, bytes) else host
    return name in allowed_hosts() or is_local_address(name)


def install(monkeypatch: Any) -> None:
    """Remplace les points d'entrée `socket` par des versions filtrées (annulé par monkeypatch)."""
    real_getaddrinfo = socket.getaddrinfo
    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex

    def guarded_getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
        if not is_allowed_host(host):
            raise ExternalNetworkAccessError(str(host))
        return real_getaddrinfo(host, *args, **kwargs)

    def check_address(sock: socket.socket, address: Any) -> None:
        if sock.family == socket.AF_UNIX or not isinstance(address, tuple):
            return
        if not is_allowed_host(address[0]):
            raise ExternalNetworkAccessError(str(address[0]))

    def guarded_connect(self: socket.socket, address: Any) -> Any:
        check_address(self, address)
        return real_connect(self, address)

    def guarded_connect_ex(self: socket.socket, address: Any) -> Any:
        check_address(self, address)
        return real_connect_ex(self, address)

    monkeypatch.setattr(socket, "getaddrinfo", guarded_getaddrinfo)
    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", guarded_connect_ex)
