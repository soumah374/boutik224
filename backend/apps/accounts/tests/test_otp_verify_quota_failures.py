"""Quotas de POST /auth/verify/ (BE-012-a) : seuls les échecs comptent (par IP, par numéro et IP).

Constats d'origine : `docs/qa/BE-012-backend.md`, MAJEUR 1 (un tiers invalide les codes d'un
autre) et MAJEUR 2 (les connexions réussies consomment le quota d'une IP souvent partagée).
"""

import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from unittest import mock

import pytest
import redis
from django.contrib.auth import get_user_model
from django.db import OperationalError, connections
from freezegun import freeze_time
from prometheus_client import REGISTRY
from rest_framework.test import APIClient

from apps.accounts import services
from apps.core.redis_client import get_redis

from .admin_otp_helpers import REASON, make_issuer
from .otp_helpers import (
    PHONE,
    PHONE_VARIANTS,
    all_redis_content,
    challenge_of,
    issue_code,
    request_otp,
    stored_entry,
    team_entry,
    verify_otp,
    wrong_code,
)

User = get_user_model()
pytestmark = pytest.mark.django_db

ATTACKER_IP = "10.66.6.6"
VICTIM_IP = "10.77.7.7"
OTHER_PHONE = "+224655111222"


def burn(client, times, ip=ATTACKER_IP, phone=PHONE, code="000000"):
    """`times` essais faux ; renvoie les statuts."""
    return [verify_otp(client, code, phone=phone, ip=ip).status_code for _ in range(times)]


def test_default_number_ip_quota_settings(settings):
    assert settings.VERIFY_NUMBER_IP_LIMIT == 6  # deux codes de 3 essais
    assert settings.VERIFY_NUMBER_IP_WINDOW_SECONDS == 900


# ------------------------------------------- MAJEUR 2 : les succès ne consomment pas le quota


def test_successful_verifications_do_not_consume_the_ip_quota(api_client, sms_outbox, settings):
    settings.VERIFY_IP_LIMIT = 2
    for index in range(5):
        phone = f"+22462200001{index}"
        code = issue_code(api_client, sms_outbox, phone=phone)
        assert verify_otp(api_client, code, phone=phone).status_code == 200


def test_successful_logins_do_not_consume_the_number_quota(api_client, sms_outbox, settings):
    settings.VERIFY_NUMBER_IP_LIMIT = 1
    for _ in range(3):
        code = issue_code(api_client, sms_outbox)
        assert verify_otp(api_client, code).status_code == 200


def test_successes_do_not_erase_previous_failures(api_client, sms_outbox, settings):
    """Un attaquant ne « recharge » pas son quota avec ses propres connexions réussies."""
    settings.VERIFY_IP_LIMIT = 3
    statuses = []
    for index in range(3):
        statuses += burn(api_client, 1)
        phone = f"+22462200002{index}"
        code = issue_code(api_client, sms_outbox, phone=phone)
        statuses.append(verify_otp(api_client, code, phone=phone, ip=ATTACKER_IP).status_code)
    assert statuses == [401, 200, 401, 200, 401, 429]
    assert burn(api_client, 1) == [429]


def test_disabled_account_counts_as_a_failure(api_client, sms_outbox, settings):
    settings.VERIFY_IP_LIMIT = 1
    User.objects.create_user(PHONE, is_active=False)
    code = issue_code(api_client, sms_outbox)
    assert verify_otp(api_client, code).status_code == 403
    assert verify_otp(api_client, code).status_code == 429


def test_login_succeeds_even_if_the_quota_cannot_be_refunded(api_client, sms_outbox, settings):
    """Code consommé et session ouverte : une panne au remboursement laisse l'essai compté."""
    settings.VERIFY_IP_LIMIT = 1
    code = issue_code(api_client, sms_outbox)
    with mock.patch("apps.accounts.verify_quota.refund", side_effect=redis.ConnectionError("down")):
        assert verify_otp(api_client, code).status_code == 200
    assert verify_otp(api_client, code).status_code == 429


def test_server_failure_after_the_proof_consumes_the_code_and_counts(
    api_client, sms_outbox, settings
):
    """MINEUR 1 de la revue BE-012, comportement fixé : code à usage unique, même sur panne."""
    settings.VERIFY_IP_LIMIT = 1
    api_client.raise_request_exception = False
    code = issue_code(api_client, sms_outbox)
    with mock.patch.object(services, "_register_device", side_effect=OperationalError("db")):
        assert verify_otp(api_client, code).status_code == 500
    assert stored_entry() == {}
    assert verify_otp(api_client, code).status_code == 429


# ----------------------------------------- MAJEUR 1 : essais erronés répétés par un tiers


def test_one_ip_cannot_keep_destroying_the_codes_of_a_number(api_client, sms_outbox):
    for _ in range(2):  # deux codes détruits : limite atteinte
        issue_code(api_client, sms_outbox)
        assert burn(api_client, 3) == [401, 401, 401]
    code = issue_code(api_client, sms_outbox)
    assert burn(api_client, 4) == [429] * 4
    assert stored_entry()["attempts"] == "0"  # le code de la victime n'est pas touché
    assert verify_otp(api_client, code, ip=VICTIM_IP).status_code == 200


def test_blocked_ip_cannot_even_use_the_right_code(api_client, sms_outbox, settings):
    settings.VERIFY_NUMBER_IP_LIMIT = 2
    code = issue_code(api_client, sms_outbox)
    burn(api_client, 2, code=wrong_code(code))
    response = verify_otp(api_client, code, ip=ATTACKER_IP)
    assert response.status_code == 429
    assert response.json()["code"] == "rate_limited"
    assert 1 <= int(response.headers["Retry-After"]) <= 900
    assert stored_entry()["attempts"] == "2"
    assert not User.objects.exists()


def test_number_quota_does_not_block_other_numbers_or_other_ips(api_client, sms_outbox, settings):
    settings.VERIFY_NUMBER_IP_LIMIT = 1
    other = issue_code(api_client, sms_outbox, phone=OTHER_PHONE)
    code = issue_code(api_client, sms_outbox)
    assert burn(api_client, 2) == [401, 429]
    assert verify_otp(api_client, other, phone=OTHER_PHONE, ip=ATTACKER_IP).status_code == 200
    assert verify_otp(api_client, code, ip=VICTIM_IP).status_code == 200


@pytest.mark.parametrize("variant", PHONE_VARIANTS)
def test_every_format_of_a_number_shares_the_quota(api_client, settings, variant):
    settings.VERIFY_NUMBER_IP_LIMIT = 1
    assert burn(api_client, 1) == [401]
    assert burn(api_client, 1, phone=variant) == [429]


def test_ipv6_addresses_of_one_subscriber_share_the_number_quota(api_client, settings):
    settings.VERIFY_NUMBER_IP_LIMIT = 1
    assert burn(api_client, 1, ip="2001:db8:1:2::1") == [401]
    assert burn(api_client, 1, ip="2001:db8:1:2:ffff::9") == [429]


def test_number_quota_resets_after_its_window(api_client, sms_outbox, settings):
    settings.VERIFY_NUMBER_IP_LIMIT = 1
    with freeze_time("2030-01-01 10:00:00") as clock:
        assert burn(api_client, 2) == [401, 429]
        clock.tick(timedelta(seconds=901))
        code = issue_code(api_client, sms_outbox)
        assert verify_otp(api_client, code, ip=ATTACKER_IP).status_code == 200


def test_requesting_a_code_by_sms_does_not_lift_the_block(api_client, sms_outbox, settings):
    settings.VERIFY_NUMBER_IP_LIMIT = 1
    issue_code(api_client, sms_outbox, ip=ATTACKER_IP)
    burn(api_client, 1)
    code = issue_code(api_client, sms_outbox, ip=ATTACKER_IP)
    assert verify_otp(api_client, code, ip=ATTACKER_IP).status_code == 429


def test_number_quota_is_the_same_for_a_number_without_any_code(api_client, settings):
    """Pas d'énumération : on compte, qu'un code ou un compte existe ou non."""
    settings.VERIFY_NUMBER_IP_LIMIT = 2
    assert burn(api_client, 3, phone=OTHER_PHONE) == [401, 401, 429]


def test_number_quota_is_reported_without_personal_data(api_client, settings, caplog):
    def reached() -> float:
        labels = {"scope": "verify_team_ip"}  # aucune demande de SMS
        return REGISTRY.get_sample_value("boutik_quota_reached_total", labels) or 0.0

    caplog.set_level(logging.DEBUG)
    settings.VERIFY_NUMBER_IP_LIMIT = 1
    before = reached()
    burn(api_client, 2)
    assert reached() == before + 1
    rendered = "\n".join(r.getMessage() + repr(r.__dict__) for r in caplog.records)
    stored = all_redis_content()
    for secret in ("622123456", ATTACKER_IP):
        assert secret not in rendered
        assert secret not in stored


# ------------------------------------------------------------- code généré depuis l'admin


def test_admin_code_works_for_a_person_blocked_by_their_own_mistakes(api_client, settings):
    settings.VERIFY_NUMBER_IP_LIMIT = 3
    assert burn(api_client, 4, ip=VICTIM_IP) == [401, 401, 401, 429]
    issued = services.issue_admin_otp(make_issuer(), PHONE, REASON)
    assert verify_otp(api_client, issued.code, ip=VICTIM_IP).status_code == 200


def test_admin_code_keeps_its_three_attempts_per_ip_and_the_block_applies_again(
    api_client, settings
):
    settings.VERIFY_NUMBER_IP_LIMIT = 3
    burn(api_client, 3)
    issued = services.issue_admin_otp(make_issuer(), PHONE, REASON)
    wrong = wrong_code(issued.code)
    assert burn(api_client, 4, code=wrong) == [401, 401, 401, 429]
    assert team_entry()["attempts"] == "3"  # une IP seule ne le détruit pas (BE-012-b)
    assert verify_otp(api_client, issued.code, ip=VICTIM_IP).status_code == 200


def test_admin_code_does_not_reset_the_global_ip_quota(api_client, settings):
    settings.VERIFY_IP_LIMIT = 2
    burn(api_client, 2)
    issued = services.issue_admin_otp(make_issuer(), PHONE, REASON)
    assert verify_otp(api_client, issued.code, ip=ATTACKER_IP).status_code == 429


# ----------------------------------------------------------------------------- concurrence


def _simultaneously(workers, call):
    barrier = threading.Barrier(workers)

    def run(index):
        client = APIClient()
        barrier.wait()
        try:
            return call(client, index)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(run, range(workers)))


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    "setting, limit, attempts_left",
    [("VERIFY_IP_LIMIT", 5, None), ("VERIFY_NUMBER_IP_LIMIT", 2, "2")],
)
def test_simultaneous_wrong_guesses_never_exceed_the_quota(
    api_client, sms_outbox, settings, setting, limit, attempts_left
):
    setattr(settings, setting, limit)
    code = issue_code(api_client, sms_outbox)
    challenge_id = challenge_of(api_client)
    wrong = wrong_code(code)
    responses = _simultaneously(
        24,
        lambda client, _: (
            verify_otp(client, wrong, ip=ATTACKER_IP, challenge_id=challenge_id).status_code
        ),
    )
    assert sorted(responses) == [401] * limit + [429] * (24 - limit)
    assert stored_entry().get("attempts") == attempts_left  # None : code détruit au 3e essai


@pytest.mark.django_db(transaction=True)
def test_simultaneous_logins_leave_the_failure_counters_at_zero(api_client, sms_outbox, settings):
    settings.VERIFY_IP_LIMIT = 6
    codes = {}
    for index in range(6):
        phone = f"+22462200003{index}"
        code = issue_code(api_client, sms_outbox, phone=phone)
        codes[index] = (phone, code, challenge_of(api_client, phone))
    responses = _simultaneously(
        6,
        lambda client, i: verify_otp(
            client, codes[i][1], phone=codes[i][0], ip=VICTIM_IP, challenge_id=codes[i][2]
        ),
    )
    assert [r.status_code for r in responses] == [200] * 6
    client = get_redis()
    keys = [k for k in client.keys("otp:verify:*") if client.type(k) == "string"]
    assert len(keys) == 7  # le compteur de l'IP et un par numéro
    assert {client.get(k) for k in keys} == {"0"}


def test_request_quota_still_applies_to_codes(api_client, sms_outbox):
    """Garde-fou : les succès illimités restent bornés par les demandes de code."""
    for _ in range(3):
        issue_code(api_client, sms_outbox)
    assert request_otp(api_client).status_code == 429


def test_number_quota_unavailable_fails_closed(api_client, sms_outbox):
    """Sans compteur fiable, le code n'est pas lu."""
    code = issue_code(api_client, sms_outbox)
    with mock.patch(
        "apps.accounts.verify_quota.get_redis", side_effect=redis.ConnectionError("down")
    ):
        response = verify_otp(api_client, wrong_code(code))
    assert response.status_code == 503
    assert response.json()["code"] == "otp_unavailable"
    assert stored_entry()["attempts"] == "0"
