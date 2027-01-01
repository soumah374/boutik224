"""Aide des tests de fuite (BE-078) : retirer le hasard (heures, empreintes) sans rien cacher."""

import logging
from datetime import UTC, datetime

import pytest

from apps.core.tests.log_helpers import records_text, without_noise, without_redis_noise

CODE = "481516"
HEX32 = "a" * 13 + CODE + "b" * 13
HEX64 = "a" * 20 + CODE + "b" * 38
UUID = f"0f8c1c2e-9a1b-4c3d-8e2f-a{CODE}0b1c2"
MOMENT = repr(datetime(2027, 1, 1, 1, 43, 9, 481516, tzinfo=UTC))
ISO = "2027-01-01T01:28:09.481516Z"


@pytest.mark.parametrize(
    "line",
    [
        '{"timestamp": "2027-01-01 01:28:38,621", "level": "WARNING"}',
        f'{{"published_at":"{ISO}"}}',
        f"{{'created_at': {MOMENT}, 'updated_at': {MOMENT}}}",
        f"{{'request_id': '{HEX32}'}}",
        f'{{"request_id": "{HEX32}"}}',
        f"{{'recipient_hash': '{HEX64}'}}",
        f"Task apps.accounts.tasks.send_otp_sms[{UUID}] succeeded",
        f"{{'data': {{'id': '{UUID}'}}}}",
        f"{{'id': UUID('{UUID}')}}",
        "<function f at 0x7f4815160621>",
    ],
)
def test_noise_is_removed_where_it_is_produced(line):
    cleaned = without_noise(line)

    for fragment in ("621", CODE):
        assert fragment not in cleaned


@pytest.mark.parametrize(
    "leak",
    [
        f"code {CODE}",
        f"{{'value': '{HEX32}'}}",
        f"{{'value': '{HEX64}'}}",
        f"{{'value': '{UUID}'}}",
        f"{{'value': {MOMENT}}}",
        f"{{'value': '{ISO}'}}",
        f"value 0x{CODE}",
        f"x50x{CODE}",
        f"{{'request_id': '{CODE}'}}",
        f"{{'recipient_hash': '{CODE}'}}",
        f"{{'created_at': '{CODE}'}}",
        "{'value': '" + "a" * 11 + "621234567" + "b" * 12 + "'}",
        "+224 621 23 45 67",
        "lat=9.500123",
        "9.5111, -13.7122",
    ],
)
def test_a_leak_stays_visible_anywhere_else(leak):
    assert without_noise(leak) == leak


@pytest.mark.parametrize(
    "line",
    [
        f"otp:quota:ip:{HEX64}",
        f"otp:code:{HEX64}:{HEX64}",
        f"otp:sms:done:{UUID}",
        f"hash={HEX64}",
        "issued_at=1794815160",
        f"ip:{HEX64}=1",
        f"otp:admin:number:{HEX64}\n12:{HEX32}",  # jeton de réservation de l'équipe
    ],
)
def test_redis_noise_is_removed_where_it_is_produced(line):
    assert CODE not in without_redis_noise(f"avant\n{line}\naprès")


@pytest.mark.parametrize(
    "leak",
    [
        CODE,
        HEX32,
        HEX64,
        UUID,
        ISO,
        MOMENT,
        f"0x{CODE}",
        f"mutation={HEX64}",
        f"otp:mutation:{HEX32}",
        f"otp:mutation:{CODE}",
        f"otp:code:{HEX64}:{CODE}",
        f"hash={CODE}",
        f"issued_at={CODE}",
        f"otp:admin:number:~\n12:{CODE}",
        f"otp:mutation:~\n12:{HEX32}",
    ],
)
def test_a_leak_stays_visible_in_redis(leak):
    assert without_redis_noise(leak) == leak


def test_records_lose_their_clock_and_thread_but_keep_message_extras_and_traceback():
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "message %s", ("argument",), None)
    record.created, record.msecs, record.relativeCreated = 1798766918.481516, 481.0, 481516.0
    record.thread = record.process = 7481516
    record.asctime = "2027-01-01 01:28:38,481"
    record.otp = "extra-visible"
    record.exc_text = "Traceback: trace-visible"

    text = records_text([record])

    assert "481" not in text
    for kept in ("message argument", "extra-visible", "trace-visible"):
        assert kept in text
