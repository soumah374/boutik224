"""BE-012-c : ni blocage d'un numéro par un tiers, ni force brute au long cours."""

from datetime import timedelta
from unittest import mock

import pytest
import redis
from freezegun import freeze_time

from apps.accounts.tests.test_otp_quota_alert import reached

from .otp_helpers import OTHER_PHONE, PHONE, code_in, request_otp, verify_otp, wrong_code

pytestmark = pytest.mark.django_db

NOON = "2026-01-01 12:00:00"
ATTACKER = "10.66.0.1"
OWNER = "10.1.1.1"
WINDOW = timedelta(minutes=15, seconds=1)


def _ask(client, ip, phone=PHONE):
    return request_otp(client, phone, ip=ip).status_code


def _spread(client, count, first=0):
    """`count` demandes acceptées sur le numéro, trois au plus par adresse et par quart d'heure."""
    for index in range(count):
        assert _ask(client, f"10.77.0.{first + index // 3}") == 202


def test_a_third_party_does_not_block_the_owner(api_client):
    assert [_ask(api_client, ATTACKER) for _ in range(5)] == [202] * 3 + [429] * 2

    assert [_ask(api_client, OWNER) for _ in range(3)] == [202] * 3


def test_a_single_address_never_uses_up_the_day_of_a_number(api_client, sms_outbox):
    with freeze_time(NOON) as clock:
        for _ in range(4 * 24 - 1):  # toute la journée, à chaque fenêtre
            for _ in range(4):
                _ask(api_client, ATTACKER)
            clock.tick(timedelta(minutes=15))
        spent = len(sms_outbox)

        assert _ask(api_client, OWNER) == 202
    assert spent == 10


def test_one_number_accepts_nine_requests_per_window_from_all_addresses(api_client, sms_outbox):
    with freeze_time(NOON) as clock:
        _spread(api_client, 9)
        refused = request_otp(api_client, ip=OWNER)
        assert (refused.status_code, refused.headers["Retry-After"]) == (429, "900")
        assert len(sms_outbox) == 9
        assert _ask(api_client, OWNER, OTHER_PHONE) == 202

        clock.tick(WINDOW)
        assert _ask(api_client, OWNER) == 202


def test_one_number_accepts_twenty_requests_per_day(api_client, sms_outbox):
    with freeze_time(NOON) as clock:
        for first, count in ((0, 9), (10, 9), (20, 2)):
            _spread(api_client, count, first)
            clock.tick(WINDOW)
        refused = request_otp(api_client, ip=OWNER)
        assert refused.status_code == 429
        assert 80_000 < int(refused.headers["Retry-After"]) < 86_400
        assert len(sms_outbox) == 20

        clock.tick(timedelta(days=1))
        assert _ask(api_client, OWNER) == 202


def test_the_guesses_on_one_number_are_bounded_per_day(api_client, sms_outbox, settings):
    """Même avec une adresse neuve à chaque requête : 20 codes, 3 essais chacun."""
    tried = 0
    with freeze_time(NOON) as clock:
        for window in range(8):
            for index in range(12):
                if _ask(api_client, f"10.{80 + window}.0.{index}") != 202:
                    continue
                wrong = wrong_code(code_in(sms_outbox[-1].message))
                for attempt in range(5):
                    ip = f"10.{100 + window}.{index}.{attempt}"
                    with mock.patch(
                        "apps.accounts.otp.hmac.compare_digest", return_value=False
                    ) as compared:
                        assert verify_otp(api_client, wrong, ip=ip).status_code == 401
                    tried += compared.called
            clock.tick(WINDOW)
    assert tried == 20 * settings.OTP_MAX_ATTEMPTS


def test_refusals_caused_by_others_do_not_use_up_the_quota_of_the_owner(api_client):
    with freeze_time(NOON) as clock:
        _spread(api_client, 9)
        clock.tick(timedelta(minutes=14))
        assert [_ask(api_client, OWNER) for _ in range(4)] == [429] * 4

        clock.tick(timedelta(minutes=1, seconds=1))
        assert [_ask(api_client, OWNER) for _ in range(3)] == [202] * 3


def test_refusals_do_not_use_up_the_day_of_the_number(api_client):
    with freeze_time(NOON) as clock:
        _spread(api_client, 9)
        for index in range(30):
            assert _ask(api_client, f"10.88.0.{index}") == 429
        clock.tick(WINDOW)

        assert _ask(api_client, OWNER) == 202


def test_an_ipv6_network_counts_as_one_address(api_client):
    statuses = [_ask(api_client, f"2001:db8:1:1::{index}") for index in range(4)]

    assert statuses == [202, 202, 202, 429]


@pytest.mark.parametrize(
    ("setting", "scope"),
    [
        ("OTP_PHONE_IP_LIMIT", "otp_phone_ip"),
        ("OTP_PHONE_IP_DAILY_LIMIT", "otp_phone_ip_daily"),
        ("OTP_PHONE_LIMIT", "otp_phone"),
        ("OTP_PHONE_DAILY_LIMIT", "otp_phone_daily"),
    ],
)
def test_each_limit_has_its_setting_and_its_alert(api_client, settings, setting, scope):
    setattr(settings, setting, 1)
    before = reached(scope)

    assert [_ask(api_client, OWNER) for _ in range(2)] == [202, 429]

    assert reached(scope) == before + 1


def test_redis_failing_between_two_quotas_sends_nothing(api_client, sms_outbox, monkeypatch):
    from apps.accounts import services

    real, keys = services.hit, []

    def fail_on_the_day(key, **kwargs):
        keys.append(key)
        if kwargs["window_seconds"] == 86_400:
            raise redis.ConnectionError("down")
        return real(key, **kwargs)

    monkeypatch.setattr(services, "hit", fail_on_the_day)

    assert _ask(api_client, OWNER) == 503
    assert sms_outbox == []
    assert not any("622123456" in key or OWNER in key for key in keys)
