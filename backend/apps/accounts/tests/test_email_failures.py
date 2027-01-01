"""BE-014-a : pannes, messages illisibles et courses entre une demande et son traitement."""

import uuid
from unittest import mock

import pytest
import redis
from freezegun import freeze_time

from apps.accounts import code_delivery, email_login, otp, tasks
from apps.accounts.delivery import DeliveryOutcome
from apps.accounts.models import EmailChange, User
from apps.core.crypto import encrypt
from apps.core.mailer import EmailPermanentError, InMemoryEmailSender
from apps.core.sms import SmsPermanentError
from apps.core.sms_providers import InMemorySmsSender

from .email_helpers import (
    CONFIRM_URL,
    EMAIL,
    VERIFY_EMAIL_URL,
    confirmation,
    give_email,
    link,
    member,
    post,
    sign_in,
    start_link,
)

pytestmark = pytest.mark.django_db
DOWN = redis.ConnectionError("down")


@pytest.fixture
def user():
    return member()


@pytest.fixture
def client(api_client, user):
    return sign_in(api_client, user)


def unavailable(response) -> bool:
    return (response.status_code, response.json()["code"]) == (503, "otp_unavailable")


@pytest.mark.parametrize("target", ["apps.accounts.otp.store_sms_code", "apps.core.rate_limit.hit"])
def test_confirmation_fails_closed_without_redis(client, sms_outbox, target):
    name = "apps.accounts.services.hit" if target.endswith(".hit") else target
    with mock.patch(name, side_effect=DOWN):
        assert unavailable(post(client, CONFIRM_URL, {}))
    assert sms_outbox == []


@pytest.mark.parametrize("name", ["consume_sms_code", "read"])
def test_verification_fails_closed_without_redis(client, email_outbox, name):
    proof = link(client)
    with mock.patch.object(otp, name, side_effect=DOWN):
        assert unavailable(post(client, VERIFY_EMAIL_URL, proof))
    assert post(client, VERIFY_EMAIL_URL, proof).status_code == 200


def test_confirmation_needs_the_sms_provider(client, settings):
    settings.SMS_PROVIDERS = []
    assert unavailable(post(client, CONFIRM_URL, {}))


def test_confirmation_by_email_while_the_channel_is_off(client, user, settings):
    give_email(user)
    settings.EMAIL_PROVIDER = ""
    response = post(client, CONFIRM_URL, {"channel": "email"})
    assert response.json()["code"] == "email_channel_disabled"


def test_account_promoted_between_the_two_steps(client, user, email_outbox):
    proof = link(client)
    User.objects.filter(phone_hash=user.phone_hash).update(role="moderator", is_staff=True)
    assert post(client, VERIFY_EMAIL_URL, proof).json()["code"] == "email_not_allowed"


def test_session_closed_while_verifying(client, email_outbox):
    proof = link(client)
    with mock.patch("apps.accounts.selectors.lock_live_session", return_value=False):
        response = post(client, VERIFY_EMAIL_URL, proof)
    assert (response.status_code, response.json()["code"]) == (401, "invalid_token")


def test_a_verified_change_survives_a_redis_failure_afterwards(client, user, email_outbox):
    proof = link(client)
    with mock.patch.object(otp, "discard_all", side_effect=DOWN):
        assert post(client, VERIFY_EMAIL_URL, proof).status_code == 200
    assert User.objects.get(pk=user.pk).email == EMAIL


# ------------------------------------------------------------------ worker


@pytest.mark.parametrize("deliver", [code_delivery.deliver_account_code, email_login.dispatch])
def test_unreadable_and_expired_messages_send_nothing(sms_outbox, email_outbox, deliver):
    identifier = str(uuid.uuid4())
    for token in ("illisible", encrypt("pas du JSON"), encrypt("{}")):
        assert deliver(identifier, token) is DeliveryOutcome.INVALID
    with freeze_time("2026-01-01 00:00:00"):
        old = encrypt("{}")
    assert deliver(identifier, old) is DeliveryOutcome.STALE
    assert sms_outbox == [] and email_outbox == []


@pytest.mark.parametrize(
    "abandon", [code_delivery.abandon_account_code, email_login.abandon_otp_email]
)
def test_abandoning_an_unreadable_message_is_harmless(abandon, caplog):
    abandon("illisible", error_type="Test")
    assert "failed" in caplog.text


def test_failed_confirmation_sms_gives_the_request_back(client, user):
    InMemorySmsSender.failure = SmsPermanentError("panne")
    for _ in range(3):
        assert post(client, CONFIRM_URL, {}).status_code == 202
    from apps.core.redis_client import get_redis

    assert get_redis().get(f"otp:quota:phone-day:{user.phone_hash}") == "0"
    assert get_redis().keys("otp:code:account:*") == []


def test_abandon_survives_a_redis_failure(client, sms_outbox, monkeypatch):
    with mock.patch.object(tasks.send_account_code, "apply_async") as published:
        post(client, CONFIRM_URL, {})
    monkeypatch.setattr(otp, "discard_sms_code", mock.Mock(side_effect=DOWN))
    token = published.call_args.kwargs["args"][1]
    code_delivery.abandon_account_code(token, error_type="Test")


@pytest.mark.parametrize("failing", ["sms", "email"])
def test_refused_notices_are_not_retried_and_forget_the_old_address(user, failing):
    from apps.accounts import email_notices

    notice = EmailChange.objects.create(user=user, kind="removed", previous_email=EMAIL)
    InMemorySmsSender.failure = SmsPermanentError("refus")
    InMemoryEmailSender.failure = EmailPermanentError("refus")
    if failing == "sms":
        email_notices.notify_phone(notice.pk)
    else:
        email_notices.notify_previous_address(notice.pk)
        assert EmailChange.objects.get().previous_email is None


def test_notices_of_a_deleted_change_do_nothing(sms_outbox, email_outbox):
    from apps.accounts import email_notices

    email_notices.notify_phone(0)
    email_notices.notify_previous_address(0)
    assert sms_outbox == [] and email_outbox == []


def test_confirmation_sms_is_sent_only_once(client, sms_outbox):
    with mock.patch.object(tasks.send_account_code, "apply_async") as published:
        post(client, CONFIRM_URL, {})
    args = published.call_args.kwargs["args"]
    tasks.send_account_code.apply(args=args)
    tasks.send_account_code.apply(args=args)
    assert len(sms_outbox) == 1


def test_wrong_proof_never_reaches_the_new_address(client, email_outbox):
    proof = confirmation(client)
    assert start_link(client, EMAIL, {**proof, "challenge_id": "autre"}).status_code == 400
    assert email_outbox == []
