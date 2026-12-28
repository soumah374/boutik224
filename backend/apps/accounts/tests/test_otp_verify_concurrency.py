"""Deux vérifications simultanées avec le bon code : une seule émet des jetons."""

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from django.contrib.auth import get_user_model
from django.db import connections
from rest_framework.test import APIClient

from apps.accounts.models import Device

from .otp_helpers import challenge_of, issue_code, verify_otp

User = get_user_model()
pytestmark = pytest.mark.django_db(transaction=True)


def test_concurrent_verifications_with_the_right_code_issue_tokens_once(api_client, sms_outbox):
    code = issue_code(api_client, sms_outbox)
    challenge_id = challenge_of(api_client)
    workers = 8
    barrier = threading.Barrier(workers)

    def attempt(index):
        client = APIClient()
        barrier.wait()
        try:
            return verify_otp(client, code, ip=f"10.3.3.{index}", challenge_id=challenge_id)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=workers) as pool:
        responses = list(pool.map(attempt, range(workers)))
    statuses = sorted(r.status_code for r in responses)
    assert statuses == [200] + [401] * (workers - 1)
    assert User.objects.count() == 1
    assert Device.objects.count() == 1
