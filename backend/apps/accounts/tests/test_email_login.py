"""BE-014-a : code de connexion par e-mail. Même réponse et même coût pour tout le monde."""

import threading
from concurrent.futures import ThreadPoolExecutor
from typing import cast
from unittest import mock

import pytest
from django.db import connections
from rest_framework.test import APIClient

from apps.accounts import tasks
from apps.accounts.models import Device, User
from apps.core.crypto import blind_index
from apps.core.mailer import EmailPermanentError, EmailTemporaryError, InMemoryEmailSender
from apps.core.redis_client import get_redis
from apps.core.sms import SmsPermanentError
from apps.core.sms_providers import InMemorySmsSender

from .email_helpers import EMAIL, give_email, member
from .factories import ModeratorFactory
from .otp_helpers import (
    PHONE,
    URL,
    all_redis_content,
    challenge_of,
    code_in,
    comparable_headers,
    verify_otp,
    wrong_code,
)

pytestmark = pytest.mark.django_db

CASES = ["unknown", "without_email", "with_email", "suspended", "team"]


def account(case: str, phone: str = PHONE, email: str = EMAIL) -> User | None:
    if case == "unknown":
        return None
    if case == "team":
        return give_email(cast(User, ModeratorFactory(verified=True, phone=phone)), email)
    user = member(phone=phone)
    if case != "without_email":
        give_email(user, email)
    if case == "suspended":
        User.objects.filter(pk=user.pk).update(is_active=False)
    return user


def ask(client, channel, phone=PHONE, ip="10.1.1.1"):
    body = {"phone": phone}
    if channel is not None:
        body["channel"] = channel
    response = client.post(URL, body, format="json", REMOTE_ADDR=ip)
    if response.status_code == 202:
        client.__dict__.setdefault("challenges", {})[phone] = response.json()["challenge_id"]
    return response


# ------------------------------------------------------------------ canaux


def test_email_only_for_a_verified_address(api_client, sms_outbox, email_outbox):
    account("with_email")
    assert ask(api_client, "email").status_code == 202
    assert sms_outbox == []
    (mail,) = email_outbox
    assert mail.to == EMAIL and mail.purpose == "otp"
    assert "5 minutes" in mail.text and "Ne le partagez avec personne" in mail.text
    assert "http" not in mail.text and code_in(mail.text) not in mail.subject


def test_both_channels_carry_the_same_code(api_client, sms_outbox, email_outbox):
    account("with_email")
    ask(api_client, "both")
    assert code_in(sms_outbox[0].message) == code_in(email_outbox[0].text)
    assert (len(sms_outbox), len(email_outbox)) == (1, 1)


@pytest.mark.parametrize("channel", [None, "sms"])
def test_default_stays_sms(api_client, sms_outbox, email_outbox, channel):
    account("with_email")
    assert ask(api_client, channel).status_code == 202
    assert len(sms_outbox) == 1 and email_outbox == []


@pytest.mark.parametrize("case", ["unknown", "without_email", "suspended", "team"])
@pytest.mark.parametrize("channel", ["email", "both"])
def test_ineligible_number_gets_the_sms(api_client, sms_outbox, email_outbox, case, channel):
    account(case)
    assert ask(api_client, channel).status_code == 202
    assert len(sms_outbox) == 1 and email_outbox == []


def test_unverified_phone_does_not_use_its_address(api_client, sms_outbox, email_outbox):
    user = account("with_email")
    User.objects.filter(phone_hash=user.phone_hash).update(phone_verified_at=None)
    ask(api_client, "email")
    assert len(sms_outbox) == 1 and email_outbox == []


@pytest.mark.parametrize("value", ["fax", "", None, ["sms", "email"]])
def test_unknown_channel_is_refused(api_client, value):
    response = api_client.post(URL, {"phone": PHONE, "channel": value}, format="json")
    assert response.status_code == 400
    assert "channel" in response.json()["details"]


# ------------------------------------------------------------- aucune fuite


@pytest.mark.parametrize("channel", ["sms", "email", "both"])
def test_request_is_identical_for_every_account(api_client, django_assert_num_queries, channel):
    """Corps, en-têtes, requêtes SQL, tâches publiées et clés écrites : rien ne dépend du compte."""
    seen = []
    for index, case in enumerate(CASES):
        phone = f"+22462211100{index}"
        account(case, phone, email=f"{case}@example.com")
        get_redis().flushdb()
        with (
            mock.patch.object(tasks.send_otp_sms, "apply_async") as sms_task,
            mock.patch.object(tasks.otp_slot, "apply_async") as slot_task,
            mock.patch.object(tasks.otp_fallback_check, "apply_async") as check_task,
            django_assert_num_queries(0),
        ):
            response = ask(api_client, channel, phone=phone)
        body = response.json()
        assert set(body) == {"expires_in", "challenge_id"}
        shapes = sorted(str(key).split(":")[1] for key in get_redis().keys("*"))
        seen.append(
            (
                response.status_code,
                body["expires_in"],
                len(body["challenge_id"]),
                comparable_headers(response),
                sms_task.call_count,
                slot_task.call_count,
                check_task.call_count,
                shapes,
            )
        )
    assert all(one == seen[0] for one in seen), seen
    assert seen[0][4:7] == ((1, 0, 0) if channel == "sms" else (0, 1, 1))


@pytest.mark.parametrize("case", CASES)
def test_delivery_failure_does_not_change_the_response(api_client, settings, case):
    settings.OTP_SMS_RETRY_DELAY = 0
    account(case)
    InMemoryEmailSender.failure = EmailPermanentError("refus")
    InMemorySmsSender.failure = SmsPermanentError("refus")
    response = ask(api_client, "both")
    assert response.status_code == 202
    assert set(response.json()) == {"expires_in", "challenge_id"}


def test_no_address_in_redis_or_logs(api_client, caplog):
    account("with_email")
    InMemoryEmailSender.failure = EmailPermanentError("refus")
    ask(api_client, "both")
    assert "awa" not in all_redis_content()
    assert "awa" not in caplog.text


# ------------------------------------------------------------- vérification


def emailed_code(client, email_outbox, channel="email") -> str:
    assert ask(client, channel).status_code == 202
    return code_in(email_outbox[-1].text)


@pytest.mark.parametrize("channel", ["email", "both"])
def test_code_received_by_email_opens_the_account(api_client, sms_outbox, email_outbox, channel):
    user = account("with_email")
    verified_at = user.phone_verified_at
    code = emailed_code(api_client, email_outbox, channel)
    response = verify_otp(api_client, code)
    assert response.status_code == 200 and response.json()["is_new_user"] is False
    assert User.objects.get(pk=user.pk).phone_verified_at == verified_at
    assert Device.objects.get().user_id == user.pk
    assert verify_otp(api_client, code).status_code == 401  # usage unique


def test_email_code_has_the_same_three_attempts(api_client, email_outbox):
    account("with_email")
    code = emailed_code(api_client, email_outbox)
    for _ in range(3):
        assert verify_otp(api_client, wrong_code(code)).status_code == 401
    assert verify_otp(api_client, code).status_code == 401


@pytest.mark.parametrize("change", ["removed", "replaced", "phone_unverified", "promoted"])
def test_email_code_dies_with_the_right_to_receive_it(api_client, email_outbox, change):
    user = account("with_email")
    code = emailed_code(api_client, email_outbox)
    mine = User.objects.filter(phone_hash=user.phone_hash)
    if change == "removed":
        mine.update(email=None, email_hash=None, email_verified_at=None)
    elif change == "replaced":
        give_email(User.objects.get(pk=user.pk), "autre@example.com")
    elif change == "phone_unverified":
        mine.update(phone_verified_at=None)
    else:
        mine.update(role="moderator", is_staff=True)
    assert verify_otp(api_client, code).status_code == 401
    assert not Device.objects.exists()


def test_email_code_never_creates_an_account(api_client, email_outbox):
    user = account("with_email")
    code = emailed_code(api_client, email_outbox)
    User.objects.filter(pk=user.pk).delete()
    assert verify_otp(api_client, code).status_code == 401
    assert not User.objects.exists()


def test_suspension_after_the_request_gives_the_same_refusal_as_sms(api_client, email_outbox):
    user = account("with_email")
    code = emailed_code(api_client, email_outbox)
    User.objects.filter(pk=user.pk).update(is_active=False)
    response = verify_otp(api_client, code)
    assert (response.status_code, response.json()["code"]) == (403, "account_disabled")


def test_team_code_and_sms_login_are_unchanged(api_client, sms_outbox, email_outbox):
    account("with_email")
    ask(api_client, None)
    assert verify_otp(api_client, code_in(sms_outbox[-1].message)).status_code == 200


# --------------------------------------------------- rien de plus en changeant de canal


def test_channels_share_the_number_quotas(api_client, sms_outbox, email_outbox):
    account("with_email")
    for channel in ("sms", "email", "both"):
        assert ask(api_client, channel).status_code == 202
    for channel in ("sms", "email", "both"):
        assert ask(api_client, channel).status_code == 429
    assert (len(sms_outbox), len(email_outbox)) == (2, 2)


def test_email_quota_falls_back_to_sms_silently(api_client, sms_outbox, email_outbox, settings):
    settings.EMAIL_ADDRESS_DAILY_LIMIT = 1
    account("with_email")
    first, second = ask(api_client, "email"), ask(api_client, "email")
    assert (first.status_code, second.status_code) == (202, 202)
    assert (len(sms_outbox), len(email_outbox)) == (1, 1)
    assert verify_otp(api_client, code_in(sms_outbox[-1].message)).status_code == 200


def test_email_failure_falls_back_to_sms(api_client, sms_outbox, settings):
    settings.OTP_SMS_RETRY_DELAY = 0
    account("with_email")
    InMemoryEmailSender.failure = EmailTemporaryError("panne")
    assert ask(api_client, "email").status_code == 202
    assert verify_otp(api_client, code_in(sms_outbox[-1].message)).status_code == 200


def test_sms_failure_on_both_keeps_the_emailed_code(api_client, email_outbox, settings):
    account("with_email")
    InMemorySmsSender.failure = SmsPermanentError("refus")
    code = emailed_code(api_client, email_outbox, "both")
    assert verify_otp(api_client, code).status_code == 200


@pytest.mark.parametrize("channel", ["email", "both"])
def test_an_sms_outage_does_not_tell_who_has_an_address(api_client, settings, channel):
    """Quotas rendus et codes supprimés diraient qui reçoit par e-mail : ni l'un ni l'autre."""
    settings.OTP_SMS_RETRY_DELAY = 0
    account("with_email", PHONE)
    account("without_email", "+224622999888", email="x@example.com")
    InMemorySmsSender.failure = SmsPermanentError("panne")
    seen = []
    for index, phone in enumerate((PHONE, "+224622999888")):
        assert ask(api_client, channel, phone=phone, ip=f"10.6.6.{index}").status_code == 202
        phone_hash = blind_index(phone)
        day = get_redis().get(f"otp:quota:phone-day:{phone_hash}")
        seen.append((day, len(get_redis().keys(f"otp:code:{phone_hash}:*"))))
    assert seen[0] == seen[1] == ("1", 1)


def test_the_sms_channel_still_gives_the_request_back(api_client, settings):
    settings.OTP_SMS_RETRY_DELAY = 0
    account("with_email")
    InMemorySmsSender.failure = SmsPermanentError("panne")
    ask(api_client, "sms")
    assert get_redis().get(f"otp:quota:phone-day:{blind_index(PHONE)}") == "0"
    assert get_redis().keys(f"otp:code:{blind_index(PHONE)}:*") == []


def test_slot_redelivery_sends_once(api_client, sms_outbox, email_outbox):
    account("with_email")
    with mock.patch.object(tasks.otp_slot, "apply_async") as published:
        ask(api_client, "both")
    args = published.call_args.kwargs["args"]
    tasks.otp_slot.apply(args=args)
    tasks.otp_slot.apply(args=args)
    assert (len(sms_outbox), len(email_outbox)) == (1, 1)


# ------------------------------------------------------------- canaux éteints


@pytest.mark.parametrize("channel", ["email", "both"])
def test_channel_off_is_said_for_every_number(api_client, settings, sms_outbox, channel):
    settings.EMAIL_PROVIDER = ""
    account("with_email")
    for index, phone in enumerate((PHONE, "+224622999888")):
        response = ask(api_client, channel, phone=phone, ip=f"10.5.5.{index}")
        assert (response.status_code, response.json()["code"]) == (409, "email_channel_disabled")
    assert sms_outbox == [] and get_redis().keys("otp:quota:phone*") == []


def test_everything_else_works_while_email_is_off(api_client, settings, sms_outbox):
    settings.EMAIL_PROVIDER = ""
    account("with_email")
    assert ask(api_client, "sms").status_code == 202


def test_without_sms_the_email_channel_still_works(api_client, settings, email_outbox):
    settings.SMS_PROVIDERS = []
    account("with_email")
    assert ask(api_client, "sms").status_code == 503
    code = emailed_code(api_client, email_outbox)
    assert verify_otp(api_client, code).status_code == 200
    other = APIClient()
    assert ask(other, "email", phone="+224622999888").status_code == 202


# ------------------------------------------------------------------ concurrence


@pytest.mark.django_db(transaction=True)
def test_concurrent_verifications_of_an_email_code_issue_tokens_once(api_client, email_outbox):
    account("with_email")
    code = emailed_code(api_client, email_outbox)
    challenge_id = challenge_of(api_client)
    workers = 6
    barrier = threading.Barrier(workers)

    def attempt(index):
        client = APIClient()
        barrier.wait()
        try:
            return verify_otp(client, code, ip=f"10.3.3.{index}", challenge_id=challenge_id)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=workers) as pool:
        statuses = sorted(r.status_code for r in pool.map(attempt, range(workers)))
    assert statuses == [200] + [401] * (workers - 1)
    assert Device.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_concurrent_requests_on_mixed_channels_share_one_quota(api_client, settings):
    account("with_email")
    channels = ["sms", "email", "both"] * 3
    barrier = threading.Barrier(len(channels))

    # Les remplacements sont posés une fois pour tous les fils.
    with (
        mock.patch.object(tasks.send_otp_sms, "apply_async"),
        mock.patch.object(tasks.otp_slot, "apply_async"),
        mock.patch.object(tasks.otp_fallback_check, "apply_async"),
        ThreadPoolExecutor(max_workers=len(channels)) as pool,
    ):

        def plain(channel):
            client = APIClient()
            barrier.wait()
            try:
                return ask(client, channel).status_code
            finally:
                connections.close_all()

        statuses = sorted(pool.map(plain, channels))
    assert statuses == [202] * 3 + [429] * 6
