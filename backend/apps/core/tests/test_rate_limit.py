"""Compteur à fenêtre fixe sur Redis : atomique, auto-réparant, sans fuite de clés."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from unittest import mock

import pytest
import redis
from freezegun import freeze_time

from apps.core.rate_limit import hit
from apps.core.redis_client import get_redis


def test_allows_up_to_limit_then_blocks():
    results = [hit("rl:a", limit=3, window_seconds=900) for _ in range(4)]
    assert [r.allowed for r in results] == [True, True, True, False]
    assert [r.count for r in results] == [1, 2, 3, 4]


def test_blocked_result_carries_remaining_window_as_retry_after():
    with freeze_time("2026-01-01 12:00:00") as clock:
        for _ in range(3):
            hit("rl:a", limit=3, window_seconds=900)
        clock.tick(timedelta(seconds=60))
        blocked = hit("rl:a", limit=3, window_seconds=900)
    assert blocked.allowed is False
    assert blocked.retry_after == 840


def test_keys_are_independent():
    for _ in range(3):
        hit("rl:a", limit=3, window_seconds=900)
    assert hit("rl:b", limit=3, window_seconds=900).allowed is True


def test_window_expires_and_counter_resets():
    with freeze_time("2026-01-01 12:00:00") as clock:
        for _ in range(4):
            hit("rl:a", limit=3, window_seconds=900)
        clock.tick(timedelta(seconds=901))
        assert hit("rl:a", limit=3, window_seconds=900).allowed is True


def test_window_is_fixed_not_extended_by_blocked_hits():
    with freeze_time("2026-01-01 12:00:00") as clock:
        for _ in range(3):
            hit("rl:a", limit=3, window_seconds=900)
        clock.tick(timedelta(seconds=800))
        assert hit("rl:a", limit=3, window_seconds=900).allowed is False
        clock.tick(timedelta(seconds=101))
        assert hit("rl:a", limit=3, window_seconds=900).allowed is True


def test_key_without_ttl_is_repaired():
    get_redis().set("rl:a", 2)  # clé orpheline sans expiration (crash entre INCR et EXPIRE)
    hit("rl:a", limit=3, window_seconds=900)
    assert 0 < get_redis().ttl("rl:a") <= 900


def test_concurrent_hits_never_exceed_limit():
    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(lambda _: hit("rl:c", limit=5, window_seconds=900), range(60)))
    assert sum(r.allowed for r in results) == 5
    assert sorted(r.count for r in results) == list(range(1, 61))


def test_redis_failure_propagates_as_redis_error():
    broken = mock.Mock()
    broken.pipeline.side_effect = redis.ConnectionError("down")
    with (
        mock.patch("apps.core.rate_limit.get_redis", return_value=broken),
        pytest.raises(redis.RedisError),
    ):
        hit("rl:a", limit=3, window_seconds=900)


def test_default_factory_builds_client_from_settings_url_without_connecting(settings):
    from apps.core import redis_client

    settings.REDIS_URL = "redis://example.invalid:6379/5"
    redis_client._client_for.cache_clear()
    client = redis_client.default_factory()
    assert client.connection_pool.connection_kwargs["host"] == "example.invalid"
    assert client.connection_pool.connection_kwargs["db"] == 5
    assert client.get_connection_kwargs()["decode_responses"] is True
    redis_client._client_for.cache_clear()


# ------------------------------------------------------------ remboursement (BE-012-a)
def test_refund_gives_one_request_back_without_extending_the_window():
    from apps.core.rate_limit import refund

    hit("quota:refund", limit=2, window_seconds=900)
    get_redis().expire("quota:refund", 100)
    refund("quota:refund", window_seconds=900)
    assert get_redis().get("quota:refund") == "0"
    assert get_redis().ttl("quota:refund") <= 100


def test_refund_after_the_window_ended_never_grants_extra_requests():
    from apps.core.rate_limit import refund

    refund("quota:gone", window_seconds=900)
    assert get_redis().get("quota:gone") == "0"  # jamais négatif
    assert 0 < get_redis().ttl("quota:gone") <= 900  # jamais de clé sans expiration
