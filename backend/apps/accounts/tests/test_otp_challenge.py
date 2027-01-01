"""Le code reçu par SMS est lié à la demande qui l'a produit (BE-012-b).

Constat d'origine : `docs/qa/BE-012-a-backend.md`, MAJEUR 1 (un tiers détruit les codes d'un
numéro). Sans l'identifiant de la demande, seul un code donné par l'équipe est essayé.
"""

import json
import logging
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

import pytest
import redis
from django.contrib.auth import get_user_model
from django.db import connections
from prometheus_client import REGISTRY
from rest_framework.test import APIClient

from apps.accounts import services
from apps.core.crypto import blind_index
from apps.core.redis_client import get_redis
from apps.core.tests.log_helpers import records_text

from .admin_otp_helpers import REASON, make_issuer
from .otp_helpers import (
    DEVICE,
    OTHER_PHONE,
    PHONE,
    VERIFY_URL,
    all_redis_content,
    code_in,
    comparable_headers,
    request_otp,
    sms_keys,
    stored_entry,
    team_entry,
    team_key,
    verify_otp,
    wrong_code,
)

User = get_user_model()
pytestmark = pytest.mark.django_db

ATTACKER_IPS = ["10.66.0.1", "10.66.0.2", "10.66.0.3"]
ATTACKER_IP = ATTACKER_IPS[0]
VICTIM_IP = "10.77.7.7"
BOGUS_ID = "A" * 43
INVALID = {"code": "invalid_otp", "message": "Code invalide ou expiré.", "details": {}}


def ask(client, sms_outbox, phone=PHONE, ip="10.1.1.1") -> tuple[str, str]:
    """Demande un code : renvoie (identifiant de la demande, code lu dans le SMS)."""
    response = request_otp(client, phone, ip=ip)
    assert response.status_code == 202
    return response.json()["challenge_id"], code_in(sms_outbox[-1].message)


def team_code(phone=PHONE, issuer=None) -> str:
    return services.issue_admin_otp(issuer or make_issuer(), phone, REASON).code


def guess(client, code, *, challenge_id, ip=ATTACKER_IP, phone=PHONE) -> int:
    return verify_otp(client, code, phone=phone, ip=ip, challenge_id=challenge_id).status_code


# ----------------------------------------------------------------- demande de code


def test_request_returns_an_opaque_random_challenge_id(api_client, sms_outbox):
    first, _ = ask(api_client, sms_outbox)
    second, _ = ask(api_client, sms_outbox)
    assert first != second
    for challenge_id in (first, second):
        assert re.fullmatch(r"[A-Za-z0-9_-]{43}", challenge_id)  # 256 bits
        assert challenge_id not in all_redis_content()  # seule son empreinte est gardée


def test_response_is_the_same_with_or_without_an_account(api_client, sms_outbox):
    User.objects.create_user(PHONE)
    known = request_otp(api_client, PHONE)
    unknown = request_otp(api_client, OTHER_PHONE)
    assert (known.status_code, unknown.status_code) == (202, 202)
    assert comparable_headers(known) == comparable_headers(unknown)
    bodies = [known.json(), unknown.json()]
    assert {frozenset(body) for body in bodies} == {frozenset({"expires_in", "challenge_id"})}
    assert bodies[0]["expires_in"] == bodies[1]["expires_in"]


# ---------------------------------------------- essais d'un tiers, sans le bon identifiant


@pytest.mark.parametrize("challenge_id", [None, BOGUS_ID])
def test_guesses_without_the_right_id_never_touch_the_sms_code(
    api_client, sms_outbox, challenge_id
):
    victim_id, code = ask(api_client, sms_outbox)
    before = stored_entry()
    for ip in ATTACKER_IPS:
        for _ in range(8):
            status = guess(api_client, wrong_code(code), challenge_id=challenge_id, ip=ip)
            assert status in (401, 429)
    assert stored_entry() == before
    assert verify_otp(api_client, code, ip=VICTIM_IP, challenge_id=victim_id).status_code == 200


def test_the_right_code_is_refused_without_its_id(api_client, sms_outbox):
    _, code = ask(api_client, sms_outbox)
    assert guess(api_client, code, challenge_id=None) == 401
    assert guess(api_client, code, challenge_id=BOGUS_ID) == 401
    assert stored_entry()["attempts"] == "0"


def test_an_id_is_bound_to_its_number(api_client, sms_outbox):
    victim_id, code = ask(api_client, sms_outbox)
    other_id, _ = ask(api_client, sms_outbox, phone=OTHER_PHONE)
    assert guess(api_client, code, challenge_id=other_id) == 401
    assert guess(api_client, code, challenge_id=victim_id, phone=OTHER_PHONE) == 401
    assert stored_entry()["attempts"] == "0"


def test_bogus_ids_from_a_shared_ip_do_not_block_the_owner(api_client, sms_outbox, settings):
    """Derrière la même IP (CGNAT), un tiers sans identifiant ne bloque pas le titulaire."""
    settings.VERIFY_NUMBER_IP_LIMIT = 2
    victim_id, code = ask(api_client, sms_outbox)
    for challenge_id in [BOGUS_ID] * 4 + [None] * 4:
        guess(api_client, "000000", challenge_id=challenge_id, ip=VICTIM_IP)
    assert verify_otp(api_client, code, ip=VICTIM_IP, challenge_id=victim_id).status_code == 200


def test_every_refusal_looks_the_same(api_client, sms_outbox):
    challenge_id, code = ask(api_client, sms_outbox)
    other = team_code(OTHER_PHONE)
    attempts = [
        ("+224655000000", "123456", BOGUS_ID),  # numéro inconnu
        (PHONE, code, BOGUS_ID),  # identifiant faux
        (PHONE, wrong_code(code), challenge_id),  # code faux
        (PHONE, code, None),  # code SMS présenté comme code de l'équipe
        (OTHER_PHONE, other, BOGUS_ID),  # code de l'équipe présenté comme code SMS
    ]
    responses = [
        verify_otp(api_client, value, phone=phone, challenge_id=identifier, ip=f"10.8.0.{index}")
        for index, (phone, value, identifier) in enumerate(attempts)
    ]
    assert [r.status_code for r in responses] == [401] * len(attempts)
    assert [r.json() for r in responses] == [INVALID] * len(attempts)
    assert len({str(comparable_headers(r)) for r in responses}) == 1


# --------------------------------------------------------- essais avec le bon identifiant


def test_three_wrong_guesses_with_the_right_id_destroy_the_code(api_client, sms_outbox):
    challenge_id, code = ask(api_client, sms_outbox)
    for _ in range(3):
        assert guess(api_client, wrong_code(code), challenge_id=challenge_id) == 401
    assert sms_keys() == []
    assert guess(api_client, code, challenge_id=challenge_id, ip=VICTIM_IP) == 401


def test_code_is_single_use(api_client, sms_outbox):
    challenge_id, code = ask(api_client, sms_outbox)
    assert guess(api_client, code, challenge_id=challenge_id) == 200
    assert guess(api_client, code, challenge_id=challenge_id) == 401


def test_each_request_keeps_its_own_code_and_attempts(api_client, sms_outbox):
    """Renvoi de code, ou demande d'un tiers : le code déjà reçu reste utilisable."""
    first_id, first = ask(api_client, sms_outbox, ip=VICTIM_IP)
    second_id, second = ask(api_client, sms_outbox, ip=ATTACKER_IP)
    for _ in range(3):
        guess(api_client, wrong_code(second), challenge_id=second_id)
    assert stored_entry(challenge_id=second_id) == {}
    assert stored_entry(challenge_id=first_id)["attempts"] == "0"
    assert guess(api_client, first, challenge_id=first_id, ip=VICTIM_IP) == 200


def test_a_success_cancels_every_other_pending_code_of_the_number(api_client, sms_outbox):
    first_id, first = ask(api_client, sms_outbox)
    second_id, second = ask(api_client, sms_outbox)
    other_id, other = ask(api_client, sms_outbox, phone=OTHER_PHONE)
    team_code()
    assert guess(api_client, second, challenge_id=second_id) == 200
    assert sms_keys() == []
    assert team_entry() == {}
    assert guess(api_client, first, challenge_id=first_id) == 401
    assert guess(api_client, other, challenge_id=other_id, phone=OTHER_PHONE) == 200


@pytest.mark.parametrize(
    "bad_id", ["", " ", "x" * 65, "a b", "é" * 10, "a/b", 12, None, ["x"], {"a": 1}]
)
def test_malformed_id_is_a_validation_error(api_client, sms_outbox, bad_id):
    _, code = ask(api_client, sms_outbox)
    response = verify_otp(api_client, code, challenge_id=None, body={"challenge_id": bad_id})
    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"
    assert "challenge_id" in response.json()["details"]
    assert stored_entry()["attempts"] == "0"


def test_surrogate_in_the_id_is_a_validation_error(api_client):
    body = json.dumps(
        {"phone": PHONE, "code": "123456", "device_id": DEVICE, "challenge_id": "\ud800"}
    )  # JSON écrit avec l'échappement : le client de test ne sait pas encoder le caractère
    response = api_client.post(VERIFY_URL, body, content_type="application/json")
    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"


def test_each_path_reports_its_quota(api_client, sms_outbox, settings):
    def reached(scope: str) -> float:
        labels = {"scope": scope}
        return REGISTRY.get_sample_value("boutik_quota_reached_total", labels) or 0.0

    settings.VERIFY_NUMBER_IP_LIMIT = 1
    before = reached("verify_number_ip"), reached("verify_team_ip")
    challenge_id, code = ask(api_client, sms_outbox)
    for _ in range(2):
        guess(api_client, wrong_code(code), challenge_id=challenge_id)
        guess(api_client, "000000", challenge_id=None)
    assert (reached("verify_number_ip"), reached("verify_team_ip")) == (
        before[0] + 1,
        before[1] + 1,
    )


def test_pending_codes_and_their_index_expire(api_client, sms_outbox):
    ask(api_client, sms_outbox)
    client = get_redis()
    for key in [*sms_keys(), f"otp:codes:{blind_index(PHONE)}"]:
        assert 0 < client.ttl(key) <= 300


def test_account_deletion_discards_every_pending_code(api_client, sms_outbox):
    user = User.objects.create_user(PHONE)
    ask(api_client, sms_outbox)
    ask(api_client, sms_outbox)
    team_code()
    services.anonymize_account(user)
    assert sms_keys() == []
    assert team_entry() == {}


# ------------------------------------------------------------- code donné par l'équipe


def test_team_code_works_without_an_id(api_client):
    code = team_code()
    assert guess(api_client, code, challenge_id=None) == 200
    assert guess(api_client, code, challenge_id=None) == 401


def test_team_code_is_not_tried_when_an_id_is_given(api_client, sms_outbox):
    challenge_id, _ = ask(api_client, sms_outbox)
    code = team_code()
    before = team_entry()
    for identifier in (challenge_id, BOGUS_ID):
        assert guess(api_client, code, challenge_id=identifier) == 401
    assert team_entry() == before


def test_an_sms_request_does_not_cancel_the_team_code(api_client, sms_outbox):
    code = team_code()
    ask(api_client, sms_outbox, ip=ATTACKER_IP)
    assert guess(api_client, code, challenge_id=None, ip=VICTIM_IP) == 200


def test_a_team_code_does_not_cancel_the_sms_code(api_client, sms_outbox):
    challenge_id, code = ask(api_client, sms_outbox)
    team_code()
    assert guess(api_client, code, challenge_id=challenge_id) == 200


def test_default_team_code_attempt_cap(settings):
    assert settings.ADMIN_OTP_CODE_MAX_ATTEMPTS == 30


def test_one_ip_cannot_destroy_the_team_code(api_client):
    code = team_code()
    wrong = wrong_code(code)
    statuses = [guess(api_client, wrong, challenge_id=None) for _ in range(6)]
    assert statuses == [401] * 6
    assert team_entry()["attempts"] == "3"  # au-delà, cette IP n'est plus prise en compte
    assert guess(api_client, code, challenge_id=None, ip=VICTIM_IP) == 200


def test_an_ip_has_only_three_guesses_on_a_team_code(api_client):
    code = team_code()
    for _ in range(3):
        guess(api_client, wrong_code(code), challenge_id=None)
    assert guess(api_client, code, challenge_id=None) == 401  # même le bon code
    assert team_entry() != {}


def test_the_team_code_is_destroyed_at_the_overall_cap(api_client, settings):
    settings.ADMIN_OTP_CODE_MAX_ATTEMPTS = 5
    code = team_code()
    for ip in ATTACKER_IPS[:2]:
        for _ in range(3):
            guess(api_client, wrong_code(code), challenge_id=None, ip=ip)
    assert team_entry() == {}
    assert guess(api_client, code, challenge_id=None, ip=VICTIM_IP) == 401


def test_a_new_team_code_gives_everyone_fresh_attempts(api_client):
    issuer = make_issuer()
    code = team_code(issuer=issuer)
    for _ in range(3):
        guess(api_client, wrong_code(code), challenge_id=None, ip=VICTIM_IP)
    code = team_code(issuer=issuer)
    assert guess(api_client, code, challenge_id=None, ip=VICTIM_IP) == 200


def test_the_two_paths_have_separate_failure_counters(api_client, sms_outbox, settings):
    settings.VERIFY_NUMBER_IP_LIMIT = 2
    challenge_id, code = ask(api_client, sms_outbox)
    assert [guess(api_client, "000000", challenge_id=None) for _ in range(3)] == [401, 401, 429]
    assert guess(api_client, wrong_code(code), challenge_id=challenge_id) == 401
    assert guess(api_client, code, challenge_id=challenge_id) == 200


def test_sms_failures_do_not_block_the_team_path(api_client, sms_outbox, settings):
    settings.VERIFY_NUMBER_IP_LIMIT = 1
    challenge_id, code = ask(api_client, sms_outbox)
    assert guess(api_client, wrong_code(code), challenge_id=challenge_id) == 401
    assert guess(api_client, "000000", challenge_id=None) == 401


def test_team_counter_does_not_reveal_whether_a_team_code_exists(api_client, settings):
    settings.VERIFY_NUMBER_IP_LIMIT = 2
    team_code()
    for phone, ip in ((PHONE, "10.9.0.1"), (OTHER_PHONE, "10.9.0.2")):
        statuses = [
            guess(api_client, "000000", challenge_id=None, phone=phone, ip=ip) for _ in range(3)
        ]
        assert statuses == [401, 401, 429]


# --------------------------------------------------------------- points voisins de la QA


def test_unavailability_does_not_count_as_a_failure(api_client, sms_outbox, settings):
    settings.VERIFY_IP_LIMIT = 1
    settings.VERIFY_NUMBER_IP_LIMIT = 1
    challenge_id, code = ask(api_client, sms_outbox)
    with mock.patch(
        "apps.accounts.otp.consume_sms_code", side_effect=redis.ConnectionError("down")
    ):
        statuses = [guess(api_client, code, challenge_id=challenge_id) for _ in range(6)]
    assert statuses == [503] * 6
    assert guess(api_client, code, challenge_id=challenge_id) == 200


@pytest.mark.parametrize(
    "target", ["apps.accounts.otp.is_pending", "apps.accounts.verify_quota.track"]
)
def test_unavailability_before_the_code_is_read_does_not_count(
    api_client, sms_outbox, settings, target
):
    settings.VERIFY_IP_LIMIT = 1
    challenge_id, code = ask(api_client, sms_outbox)
    with mock.patch(target, side_effect=redis.ConnectionError("down")):
        assert guess(api_client, code, challenge_id=challenge_id) == 503
    assert guess(api_client, code, challenge_id=challenge_id) == 200


def test_requests_refused_by_the_number_quota_do_not_consume_the_ip_quota(api_client, settings):
    settings.VERIFY_NUMBER_IP_LIMIT = 1
    settings.VERIFY_IP_LIMIT = 3
    assert [guess(api_client, "000000", challenge_id=None) for _ in range(6)] == [401] + [429] * 5
    assert guess(api_client, "000000", challenge_id=None, phone=OTHER_PHONE) == 401


def test_the_index_of_failure_counters_expires(api_client, settings):
    guess(api_client, "000000", challenge_id=None)
    ttl = get_redis().ttl(f"otp:verify:fails:{blind_index(PHONE)}")
    assert 0 < ttl <= settings.VERIFY_NUMBER_IP_WINDOW_SECONDS


# -------------------------------------------------------------------------- journaux


def test_neither_id_code_nor_number_reach_the_logs(api_client, sms_outbox, settings, caplog):
    caplog.set_level(logging.DEBUG)
    settings.VERIFY_NUMBER_IP_LIMIT = 2
    challenge_id, code = ask(api_client, sms_outbox)
    team = team_code(OTHER_PHONE)
    guess(api_client, wrong_code(code), challenge_id=challenge_id)
    guess(api_client, "abc", challenge_id=challenge_id)
    guess(api_client, team, challenge_id=None, phone=OTHER_PHONE, ip=VICTIM_IP)
    with mock.patch("apps.accounts.otp.is_pending", side_effect=redis.ConnectionError("x")):
        guess(api_client, code, challenge_id=challenge_id, ip=VICTIM_IP)
    guess(api_client, code, challenge_id=challenge_id, ip=VICTIM_IP)
    for _ in range(3):
        guess(api_client, "000000", challenge_id=None)
    rendered = records_text(caplog.records)
    assert rendered  # le quota atteint et la panne sont bien journalisés
    for secret in (challenge_id, code, team, "622123456", "622654321"):
        assert secret not in rendered
        assert secret not in all_redis_content()


# ----------------------------------------------------------------------- concurrence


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
def test_simultaneous_verifications_of_two_codes_open_one_session(api_client, sms_outbox):
    pairs = [ask(api_client, sms_outbox), ask(api_client, sms_outbox)]
    statuses = _simultaneously(
        8,
        lambda client, i: guess(
            client, pairs[i % 2][1], challenge_id=pairs[i % 2][0], ip=f"10.4.4.{i}"
        ),
    )
    assert sorted(statuses) == [200] + [401] * 7


@pytest.mark.django_db(transaction=True)
def test_simultaneous_guesses_from_one_ip_stay_within_three_team_attempts(api_client, settings):
    settings.VERIFY_NUMBER_IP_LIMIT = 100
    settings.VERIFY_IP_LIMIT = 100
    code = team_code()
    wrong = wrong_code(code)
    statuses = _simultaneously(
        8, lambda client, _: guess(client, wrong, challenge_id=None, ip=ATTACKER_IP)
    )
    assert statuses == [401] * 8
    assert team_entry()["attempts"] == "3"
    assert get_redis().ttl(team_key()) > 0


@pytest.mark.django_db(transaction=True)
def test_simultaneous_right_team_code_succeeds_once(api_client):
    code = team_code()
    statuses = _simultaneously(
        8, lambda client, i: guess(client, code, challenge_id=None, ip=f"10.5.5.{i}")
    )
    assert sorted(statuses) == [200] + [401] * 7


def test_account_deletion_succeeds_when_redis_cannot_discard_the_codes():
    """Les codes expirent d'eux-mêmes : une panne ici ne retient pas le compte."""
    user = User.objects.create_user(PHONE)
    with mock.patch("apps.accounts.otp.discard_all", side_effect=redis.ConnectionError("down")):
        services.anonymize_account(user)
    user.refresh_from_db()
    assert user.anonymized_at is not None
