"""Vérification atomique d'un code dans Redis : essais, usage unique, concurrence."""

import threading
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

import pytest
import redis

from apps.accounts import otp
from apps.core.crypto import blind_index
from apps.core.redis_client import get_redis

PHONE_HASH = blind_index("+224622123456")
REQUEST = "demande-de-test"
KEY = otp.sms_code_key(PHONE_HASH, REQUEST)


def consume(code):
    return otp.consume_sms_code(PHONE_HASH, REQUEST, code)


@pytest.fixture
def stored():
    otp.store_sms_code(PHONE_HASH, REQUEST, "123456")


def test_correct_code_returns_true_and_deletes_the_entry(stored):
    assert consume("123456") is True
    assert get_redis().exists(KEY) == 0


def test_wrong_code_returns_false_and_increments(stored):
    assert consume("654321") is False
    assert get_redis().hget(KEY, "attempts") == "1"
    assert get_redis().ttl(KEY) > 0  # TTL d'origine conservé


def test_third_failure_deletes_the_entry(stored):
    for _ in range(3):
        assert consume("654321") is False
    assert get_redis().exists(KEY) == 0
    assert consume("123456") is False


def test_absent_entry_returns_false_and_creates_nothing():
    assert consume("123456") is False
    assert get_redis().keys("*") == []


def test_entry_already_at_max_attempts_is_refused_and_removed(stored):
    get_redis().hset(KEY, "attempts", 3)
    assert consume("123456") is False
    assert get_redis().exists(KEY) == 0


def test_corrupted_entry_without_hash_is_refused_and_removed():
    get_redis().hset(KEY, "attempts", 1)
    assert consume("123456") is False
    assert get_redis().exists(KEY) == 0


def test_hash_comparison_is_constant_time(stored):
    with mock.patch("apps.accounts.otp.hmac.compare_digest", return_value=True) as compare:
        assert consume("000000") is True
    compare.assert_called_once()


def test_concurrent_correct_codes_succeed_exactly_once(stored):
    barrier = threading.Barrier(20)

    def attempt(_):
        barrier.wait()
        return consume("123456")

    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(attempt, range(20)))
    assert results.count(True) == 1


def test_concurrent_wrong_guesses_never_exceed_the_attempt_budget(stored):
    """30 devinettes simultanées : le code est détruit et le bon code ensuite refusé."""
    barrier = threading.Barrier(30)

    def attempt(_):
        barrier.wait()
        return consume("654321")

    with ThreadPoolExecutor(max_workers=30) as pool:
        assert not any(pool.map(attempt, range(30)))
    assert get_redis().exists(KEY) == 0
    assert consume("123456") is False


def test_contention_that_never_ends_raises_redis_error():
    pipeline = mock.MagicMock()
    pipe = pipeline.pipeline.return_value.__enter__.return_value
    pipe.hgetall.return_value = {"hash": "x", "attempts": "0"}
    pipe.smembers.return_value = set()
    pipe.execute.side_effect = redis.WatchError()
    with (
        mock.patch("apps.accounts.otp.get_redis", return_value=pipeline),
        pytest.raises(redis.RedisError),
    ):
        consume("123456")
    assert pipe.execute.call_count == otp.MAX_WATCH_RETRIES
