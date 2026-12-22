"""Garde-fou réseau des tests (BE-002-a, M2) : aucune sortie vers un hôte externe.

Autorisé : boucle locale, réseau privé (base PostGIS et Redis du compose), sockets Unix,
`responses` (qui n'ouvre aucun socket). Bloqué : tout le reste, y compris la résolution DNS
d'un nom externe.
"""

import socket

import pytest
import requests
import responses

from apps.core.tests.network_guard import ExternalNetworkAccessError


def test_dns_resolution_of_an_external_host_is_blocked():
    with pytest.raises(ExternalNetworkAccessError):
        socket.getaddrinfo("example.invalid", 443)


def test_requests_to_an_external_host_are_blocked():
    with pytest.raises(ExternalNetworkAccessError):
        requests.get("https://api.orange-money.example/pay", timeout=1)


def test_connecting_to_a_public_ip_is_blocked():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        with pytest.raises(ExternalNetworkAccessError):
            sock.connect(("93.184.216.34", 80))
    finally:
        sock.close()


def test_the_error_names_the_host_and_the_remedy():
    with pytest.raises(ExternalNetworkAccessError, match=r"example\.invalid.*responses"):
        socket.getaddrinfo("example.invalid", 443)


def test_loopback_stays_reachable():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    client = socket.create_connection(server.getsockname(), timeout=2)
    client.close()
    server.close()


def test_localhost_name_resolves():
    assert socket.getaddrinfo("localhost", 80)


def test_private_network_addresses_are_not_blocked_by_the_guard():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(0.2)
    try:
        # Adresse privée non routable ici : l'échec doit venir du réseau, pas du garde-fou.
        with pytest.raises(OSError):
            sock.connect(("10.255.255.1", 9))
    finally:
        sock.close()


@responses.activate
def test_mocked_http_calls_still_work():
    responses.get("https://sms.example.test/ok", json={"ok": True})
    assert requests.get("https://sms.example.test/ok", timeout=1).json() == {"ok": True}
