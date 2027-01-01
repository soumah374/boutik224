"""Aide des tests de fuite (BE-078) : retirer le hasard (heures, empreintes) sans rien cacher."""

import logging
from datetime import UTC, datetime

import pytest

from apps.core.tests.log_helpers import records_text, without_noise


@pytest.mark.parametrize(
    "noise",
    [
        '{"timestamp": "2027-01-01 01:28:38,621", "level": "WARNING"}',
        '"published_at":"2027-01-01T01:28:09.500123Z"',
        "2027-01-01T01:28:09.500123+00:00",
        repr(datetime(2027, 1, 1, 1, 43, 9, 481516, tzinfo=UTC)),
        "otp:quota:ip:" + "a" * 20 + "481516" + "b" * 38,
        "request_id=" + "a" * 13 + "481516" + "b" * 13,
        "0f8c1c2e-9a1b-4c3d-8e2f-a4815160b1c2",
        "<object at 0x7f4815160621>",
    ],
)
def test_times_digests_and_addresses_are_removed(noise):
    cleaned = without_noise(noise)

    for fragment in ("621", "481516", "500123"):
        assert fragment not in cleaned


@pytest.mark.parametrize(
    "leak",
    [
        "code 481516",
        "otp=481516",
        "code:481516:attempts",
        "621234567",
        "+224 621 23 45 67",
        "lat=9.500123",
        "9.5111, -13.7122",
        "le 2027-01-01 code 481516",
        "9" * 32,  # que des chiffres : pas une empreinte
        "x50x481516",  # « 0x » au milieu d'un jeton : pas une adresse
        "a" * 20 + "481516" + "b" * 10,  # pas une taille d'empreinte
    ],
)
def test_what_could_be_a_leak_is_kept(leak):
    assert without_noise(leak) == leak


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
