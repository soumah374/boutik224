"""BE-014-a, revue QA : les quotas e-mail ne disent ni qu'un numéro a une adresse, ni laquelle,
et ne se contournent pas."""

from typing import cast
from unittest import mock

import pytest

from apps.accounts import email_quota, tasks
from apps.accounts.models import User
from apps.core.mailer import InMemoryEmailSender
from apps.core.redis_client import get_redis
from apps.core.sms_providers import InMemorySmsSender

from .email_helpers import EMAIL, forget_quotas, give_email, member, sign_in, start_link
from .factories import ModeratorFactory
from .otp_helpers import URL

pytestmark = pytest.mark.django_db

VICTIM = "+224622500500"
ATTACKER_IP = "10.66.6.6"
CASES = ["unknown", "without_email", "with_email", "suspended", "team"]


def ask(client, phone, channel="email", ip=ATTACKER_IP):
    response = client.post(URL, {"phone": phone, "channel": channel}, format="json", REMOTE_ADDR=ip)
    assert response.status_code == 202, response.content
    return response


def victim(case: str, email: str = "victime@example.com") -> None:
    if case == "unknown":
        return
    if case == "team":
        give_email(cast(User, ModeratorFactory(verified=True, phone=VICTIM)), email)
        return
    user = member(phone=VICTIM)
    if case != "without_email":
        give_email(user, email)
    if case == "suspended":
        User.objects.filter(pk=user.pk).update(is_active=False)


def own_accounts(count: int) -> list[str]:
    phones = [f"+2246226000{index:02d}" for index in range(count)]
    for index, phone in enumerate(phones):
        give_email(member(phone=phone), f"attaquant{index}@example.org")
    return phones


def shared_counters() -> dict[str, str]:
    """Les compteurs qu'une demande d'un tiers partage avec les autres."""
    redis = get_redis()
    keys = [*redis.keys("email:quota:login-ip*"), *redis.keys("email:quota:global*")]
    return {str(key): str(redis.get(key)) for key in sorted(map(str, keys))}


def received_by(emails: list[tuple[str, str]]) -> list[str]:
    """Canal par lequel chaque code de l'attaquant est arrivé."""
    channels = []
    for phone, email in emails:
        if any(m.to == email for m in InMemoryEmailSender.sent):
            channels.append("email")
        elif any(s.to == phone for s in InMemorySmsSender.sent):
            channels.append("sms")
        else:
            channels.append("rien")
    return channels


@pytest.mark.parametrize("limit", ["EMAIL_IP_HOURLY_LIMIT", "EMAIL_GLOBAL_DAILY_LIMIT"])
def test_the_attackers_own_channel_does_not_depend_on_the_victim(
    api_client, settings, sms_outbox, email_outbox, limit
):
    """Attaque de la revue QA : viser un numéro, puis compter ses propres e-mails restants."""
    setattr(settings, limit, 2)
    seen = {}
    for case in ("without_email", "with_email"):
        get_redis().flushdb()
        sms_outbox.clear()
        email_outbox.clear()
        User.objects.all().delete()
        victim(case)
        first, second = own_accounts(2)
        ask(api_client, VICTIM)
        ask(api_client, first)
        ask(api_client, second)
        seen[case] = received_by(
            [(first, "attaquant0@example.org"), (second, "attaquant1@example.org")]
        )
    assert seen["without_email"] == seen["with_email"] == ["email", "sms"]


def test_attack_filling_the_default_quota(api_client, sms_outbox, email_outbox, settings):
    """Comme le rapport, avec le plafond par défaut : 18 envois, la cible, puis deux sondes."""
    settings.OTP_IP_LIMIT = 1000  # les fenêtres OTP et e-mail décalées reviennent à cela
    seen = {}
    for case in ("without_email", "with_email"):
        get_redis().flushdb()
        sms_outbox.clear()
        email_outbox.clear()
        User.objects.all().delete()
        victim(case)
        fillers, mine = own_accounts(18), own_accounts_extra()
        for phone in fillers:
            ask(api_client, phone)
        ask(api_client, VICTIM)
        for phone, _ in mine:
            ask(api_client, phone)
        seen[case] = received_by(mine)
    assert seen["without_email"] == seen["with_email"] == ["email", "sms"]


def own_accounts_extra() -> list[tuple[str, str]]:
    pairs = []
    for index in range(2):
        phone, email = f"+2246228000{index:02d}", f"sonde{index}@example.org"
        give_email(member(phone=phone), email)
        pairs.append((phone, email))
    return pairs


@pytest.mark.parametrize("channel", ["email", "both"])
def test_shared_counters_are_the_same_for_every_account(api_client, channel, settings):
    seen = []
    for case in [*CASES, "box_exhausted"]:
        get_redis().flushdb()
        User.objects.all().delete()
        settings.EMAIL_ADDRESS_DAILY_LIMIT = 0 if case == "box_exhausted" else 10
        victim("with_email" if case == "box_exhausted" else case)
        ask(api_client, VICTIM, channel)
        seen.append(shared_counters())
    assert seen[0] and all(one == seen[0] for one in seen), seen


def test_a_refused_request_is_not_given_back_when_dispatch_fails(api_client, settings):
    """Un routage abandonné ne rend rien : il échoue après la lecture du compte."""
    settings.OTP_SMS_RETRY_DELAY = 0
    victim("with_email")
    with mock.patch.object(email_quota, "allow_box", side_effect=RuntimeError("panne")):
        ask(api_client, VICTIM)
    day = [str(get_redis().get(key)) for key in get_redis().keys("otp:quota:phone-day:*")]
    assert day == ["1"]


# ------------------------------------------------------------------ la boîte


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("awa+1@example.com", "awa@example.com"),
        ("Awa+a+b@Example.com", "awa@example.com"),
        ("a.w.a@gmail.com", "awa@gmail.com"),
        ("awa+x@googlemail.com", "a.wa@gmail.com"),
    ],
)
def test_aliases_share_one_box_quota(first, second):
    assert email_quota.box_key(first) == email_quota.box_key(second)


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("a.wa@example.com", "awa@example.com"),
        ("+awa@example.com", "+mariama@example.com"),
        ("awa@example.com", "awa@example.org"),
    ],
)
def test_other_boxes_keep_their_own_quota(first, second):
    assert email_quota.box_key(first) != email_quota.box_key(second)


def test_aliases_cannot_flood_a_third_party(api_client, email_outbox, settings):
    client = sign_in(api_client, member())
    for index in range(8):
        forget_quotas()
        assert start_link(client, f"victime+{index:02d}@example.com").status_code == 202
    assert len(email_outbox) == settings.EMAIL_LINK_ADDRESS_DAILY_LIMIT == 5


def test_link_requests_do_not_use_up_the_owners_login_codes(api_client, email_outbox):
    victim("with_email")
    attacker = sign_in(type(api_client)(), member())
    for _ in range(7):
        forget_quotas()
        start_link(attacker, "victime@example.com")
    sent = len(email_outbox)
    ask(api_client, VICTIM, ip="10.8.8.8")
    assert len(email_outbox) == sent + 1


def test_one_address_ip_cannot_exhaust_the_owners_box(api_client, email_outbox):
    victim("with_email")
    for _ in range(8):
        forget_quotas()
        ask(api_client, VICTIM)
    assert len(email_outbox) == 5
    forget_quotas()
    ask(api_client, VICTIM, ip="10.9.9.9")  # le titulaire, ailleurs
    assert len(email_outbox) == 6


def test_one_ip_cannot_exhaust_the_global_quota(api_client, settings):
    settings.EMAIL_IP_DAILY_LIMIT = 3
    for index in range(6):
        forget_quotas()
        ask(api_client, f"+22462290000{index}")
    assert get_redis().get("email:quota:global") == "3"


def test_login_and_account_mails_have_their_own_global_quota(api_client, settings, email_outbox):
    settings.EMAIL_GLOBAL_DAILY_LIMIT = 0
    client = sign_in(api_client, member())
    assert start_link(client, EMAIL).status_code == 202
    assert len(email_outbox) == 1


def test_a_retried_message_counts_once_on_the_box(settings):
    settings.EMAIL_ADDRESS_DAILY_LIMIT = 2
    assert email_quota.allow_box(EMAIL, "ip", "message-1")
    assert email_quota.allow_box(EMAIL, "ip", "message-1")
    assert email_quota.allow_box(EMAIL, "autre", "message-2")
    assert not email_quota.allow_box(EMAIL, "autre", "message-3")


def test_a_second_dispatch_attempt_counts_the_box_once(api_client, email_outbox, settings):
    settings.OTP_SMS_RETRY_DELAY = 0
    victim("with_email")
    real = tasks.send_otp_email.apply_async
    failures = iter([RuntimeError("broker")])

    def flaky(*args, **kwargs):
        for error in failures:
            raise error
        return real(*args, **kwargs)

    with mock.patch.object(tasks.send_otp_email, "apply_async", side_effect=flaky):
        ask(api_client, VICTIM)
    box = [
        str(get_redis().get(key))
        for key in get_redis().keys("email:quota:box:*")
        if str(key).count(":") == 3
    ]
    assert box == ["1"] and len(email_outbox) == 1
