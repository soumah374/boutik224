"""Rafraîchissements simultanés du même jeton, sur PostgreSQL réel (BE-013, BE-013-b)."""

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from django.db import connections
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Device

from .session_helpers import login, refresh

pytestmark = pytest.mark.django_db(transaction=True)


def _race(token: str, workers: int):
    barrier = threading.Barrier(workers)

    def attempt(index):
        client = APIClient()
        barrier.wait()
        try:
            return refresh(client, token, ip=f"10.4.4.{index}")
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(attempt, range(workers)))


@pytest.mark.parametrize("workers", [2, 8])
def test_concurrent_refreshes_of_the_same_token_all_get_the_same_current_token(
    api_client, sms_outbox, workers
):
    """BE-013-b : le premier fait la rotation, les suivants sont des rejeux dans le délai."""
    token = login(api_client, sms_outbox)["refresh"]
    responses = _race(token, workers)
    assert [r.status_code for r in responses] == [200] * workers
    device = Device.objects.get()
    assert not device.is_revoked
    assert {str(RefreshToken(r.json()["refresh"])["jti"]) for r in responses} == {
        device.refresh_jti
    }
    assert refresh(api_client, responses[0].json()["refresh"]).status_code == 200


def test_without_grace_concurrent_refreshes_succeed_at_most_once(api_client, sms_outbox, settings):
    settings.REFRESH_REUSE_GRACE_SECONDS = 0
    token = login(api_client, sms_outbox)["refresh"]
    responses = _race(token, 8)
    statuses = sorted(r.status_code for r in responses)
    assert statuses.count(200) <= 1
    assert set(statuses) <= {200, 401}
    assert statuses.count(401) >= 7
    device = Device.objects.get()
    # le perdant a rejoué un jeton déjà consommé : réutilisation => famille révoquée
    assert device.is_revoked
    for response in responses:
        if response.status_code == 200:
            assert refresh(api_client, response.json()["refresh"]).status_code == 401


def test_sequential_chain_is_unaffected_by_locking(api_client, sms_outbox):
    token = login(api_client, sms_outbox)["refresh"]
    for _ in range(3):
        response = refresh(api_client, token)
        assert response.status_code == 200
        token = response.json()["refresh"]
    assert not Device.objects.get().is_revoked
