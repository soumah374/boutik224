"""BE-014-a : ajouter, vérifier, changer et retirer son adresse e-mail."""

import pytest

from apps.accounts import tasks
from apps.accounts.models import AdminOtpIssue, User
from apps.core.crypto import blind_index
from apps.core.mailer import EmailTemporaryError, InMemoryEmailSender
from apps.core.outbox import OutboxEvent
from apps.core.tasks import dispatch_event

from .email_helpers import (
    ADD_URL,
    CHANNELS_URL,
    CONFIRM_URL,
    EMAIL,
    NEW_EMAIL,
    REMOVE_URL,
    VERIFY_EMAIL_URL,
    confirmation,
    forget_quotas,
    give_email,
    link,
    member,
    post,
    sign_in,
    start_link,
)
from .factories import ModeratorFactory
from .otp_helpers import all_redis_content, code_in, request_otp, verify_otp, wrong_code

pytestmark = pytest.mark.django_db


@pytest.fixture
def user():
    return member()


@pytest.fixture
def client(api_client, user):
    return sign_in(api_client, user)


def reload(user):
    return User.objects.get(pk=user.pk)


def relay():
    """Ce que fait le worker des événements (le relais publie par `send_task`, jamais immédiat)."""
    for event in OutboxEvent.objects.order_by("id"):
        dispatch_event.apply(args=[str(event.uid), event.event_type, event.payload])


# ------------------------------------------------------------------ ajout


def test_add_then_verify_links_the_address(client, user, sms_outbox, email_outbox):
    proof = link(client, "Awa@Example.com")
    assert reload(user).email is None  # pas encore vérifiée
    assert email_outbox[-1].to == "Awa@example.com"
    response = post(client, VERIFY_EMAIL_URL, proof)
    assert response.status_code == 200
    assert response.json() == {"email_masked": "A***@e***.com"}
    linked = reload(user)
    assert linked.email == "Awa@example.com" and linked.email_verified_at is not None
    assert linked.email_hash == blind_index("email:awa@example.com")
    assert client.get("/api/v1/me/").json()["email_masked"] == "A***@e***.com"


def test_profile_without_address(client):
    assert client.get("/api/v1/me/").json()["email_masked"] is None


def test_messages_are_short_french_text_without_link(client, sms_outbox, email_outbox):
    link(client)
    confirm_sms, mail = sms_outbox[-1].message, email_outbox[-1]
    assert "e-mail" in confirm_sms and "Ne le partagez avec personne" in confirm_sms
    assert len(confirm_sms) <= 160
    assert "5 minutes" in mail.text and "Ne le partagez avec personne" in mail.text
    assert "http" not in mail.text and "www." not in mail.text
    assert code_in(mail.text) not in mail.subject


def test_address_is_encrypted_at_rest_and_absent_from_redis(client, user, email_outbox):
    proof = link(client)
    assert "awa" not in all_redis_content()
    post(client, VERIFY_EMAIL_URL, proof)
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute("SELECT email, email_hash FROM accounts_user WHERE id = %s", [user.pk])
        stored = " ".join(cursor.fetchone())
    assert "awa" not in stored and "example" not in stored
    assert "awa" not in all_redis_content()


@pytest.mark.parametrize("url", [ADD_URL, CONFIRM_URL, VERIFY_EMAIL_URL, REMOVE_URL])
def test_session_is_required(api_client, url):
    assert api_client.post(url, {}, format="json").status_code == 401


def test_invalid_address_keeps_the_confirmation_code(client, email_outbox):
    proof = confirmation(client)
    response = start_link(client, "pas une adresse", proof)
    assert response.status_code == 400
    assert response.json()["details"] == {"email": ["Adresse e-mail invalide."]}
    assert start_link(client, EMAIL, proof).status_code == 202


# ------------------------------------------------------------ session volée


def test_a_session_alone_cannot_add_an_address(client, user, email_outbox):
    response = post(client, ADD_URL, {"email": EMAIL, "challenge_id": "inconnu", "code": "123456"})
    assert response.status_code == 400
    assert response.json()["code"] == "invalid_code"
    assert email_outbox == [] and reload(user).email is None


def test_confirmation_code_goes_to_the_account_phone(client, user, sms_outbox):
    confirmation(client)
    assert sms_outbox[-1].to == user.phone


def test_confirmation_code_is_single_use(client, email_outbox):
    proof = confirmation(client)
    assert start_link(client, EMAIL, proof).status_code == 202
    assert start_link(client, NEW_EMAIL, proof).status_code == 400


def test_confirmation_code_has_three_attempts(client):
    proof = confirmation(client)
    bad = {**proof, "code": wrong_code(proof["code"])}
    for _ in range(3):
        assert start_link(client, EMAIL, bad).status_code == 400
    assert start_link(client, EMAIL, proof).status_code == 400


def test_login_code_does_not_confirm_and_confirmation_code_does_not_log_in(
    client, user, api_client, sms_outbox
):
    proof = confirmation(client)
    anonymous = type(api_client)()
    assert (
        verify_otp(
            anonymous, proof["code"], user.phone, challenge_id=proof["challenge_id"]
        ).status_code
        == 401
    )
    assert request_otp(anonymous, user.phone).status_code == 202
    login = {
        "challenge_id": anonymous.challenges[user.phone],
        "code": code_in(sms_outbox[-1].message),
    }
    assert start_link(client, EMAIL, login).status_code == 400


def test_confirmation_code_of_another_account_is_useless(client, api_client):
    proof = confirmation(client)
    other = sign_in(type(api_client)(), member())
    assert start_link(other, EMAIL, proof).status_code == 400


def test_confirmation_counts_against_the_number_quotas(client, user, api_client, sms_outbox):
    for _ in range(3):
        confirmation(client)
    assert post(client, CONFIRM_URL, {}).status_code == 429
    assert request_otp(type(api_client)(), user.phone, ip="10.7.7.7").status_code == 429


def test_confirmation_needs_a_verified_phone(api_client):
    client = sign_in(api_client, member(phone="+224622000999"))
    User.objects.filter(phone_hash=blind_index("+224622000999")).update(phone_verified_at=None)
    response = post(client, CONFIRM_URL, {})
    assert (response.status_code, response.json()["code"]) == (409, "phone_not_verified")


def test_confirmation_by_email_needs_a_verified_address(client):
    response = post(client, CONFIRM_URL, {"channel": "email"})
    assert (response.status_code, response.json()["code"]) == (409, "email_not_set")


def test_confirmation_channel_is_one_of_two(client):
    assert post(client, CONFIRM_URL, {"channel": "both"}).status_code == 400


# --------------------------------------------------------- changement, retrait


def test_old_address_stays_until_the_new_one_is_verified(client, user, email_outbox):
    give_email(user)
    proof = link(client, NEW_EMAIL)
    assert reload(user).email == EMAIL
    assert post(client, VERIFY_EMAIL_URL, proof).status_code == 200
    assert reload(user).email == NEW_EMAIL


def test_changing_the_address_needs_a_code_received_by_sms(client, user, email_outbox):
    """Revue QA : qui lit la boîte actuelle et tient une session ne doit pas la remplacer."""
    give_email(user)
    proof = confirmation(client, channel="email")
    sent = len(email_outbox)

    response = start_link(client, NEW_EMAIL, proof)

    assert (response.status_code, response.json()["code"]) == (409, "sms_confirmation_required")
    assert len(email_outbox) == sent and reload(user).email == EMAIL
    # Le code n'est pas consommé : il confirme encore le retrait.
    assert post(client, REMOVE_URL, proof).status_code == 204


def test_an_unknown_confirmation_is_an_invalid_code(client, user):
    give_email(user)
    response = start_link(client, NEW_EMAIL, {"challenge_id": "x", "code": "123456"})
    assert (response.status_code, response.json()["code"]) == (400, "invalid_code")


def test_current_address_can_confirm_its_own_removal(client, user, email_outbox, sms_outbox):
    give_email(user)
    proof = confirmation(client, channel="email")
    assert email_outbox[-1].to == EMAIL and sms_outbox == []
    assert post(client, REMOVE_URL, proof).status_code == 204


def test_changing_the_address_forgets_the_pending_codes(client, user):
    """Un code demandé par l'ancienne adresse ne sert plus une fois celle-ci remplacée."""
    give_email(user)
    verification = link(client, NEW_EMAIL)
    older = confirmation(client, channel="email")

    assert post(client, VERIFY_EMAIL_URL, verification).status_code == 200

    response = post(client, REMOVE_URL, older)
    assert (response.status_code, response.json()["code"]) == (400, "invalid_code")
    assert reload(user).email == NEW_EMAIL


def test_removing_the_address_forgets_the_pending_codes(client, user):
    """Sinon un ajout en attente remettrait une adresse après son retrait."""
    give_email(user)
    verification = link(client, NEW_EMAIL)

    assert post(client, REMOVE_URL, confirmation(client)).status_code == 204

    response = post(client, VERIFY_EMAIL_URL, verification)
    assert (response.status_code, response.json()["code"]) == (400, "invalid_code")
    assert reload(user).email is None


def test_removal_needs_a_code(client, user):
    give_email(user)
    response = post(client, REMOVE_URL, {"challenge_id": "x", "code": "123456"})
    assert response.status_code == 400 and reload(user).email == EMAIL
    assert post(client, REMOVE_URL, confirmation(client)).status_code == 204
    gone = reload(user)
    assert (gone.email, gone.email_hash, gone.email_verified_at) == (None, None, None)


def test_removal_without_address_is_harmless(client, sms_outbox):
    assert post(client, REMOVE_URL, confirmation(client)).status_code == 204
    assert not OutboxEvent.objects.filter(event_type="account.email_changed").exists()


# ------------------------------------------------------- titulaire prévenu


def test_holder_is_told_of_an_addition(client, user, sms_outbox, email_outbox):
    post(client, VERIFY_EMAIL_URL, link(client))
    before = (len(sms_outbox), len(email_outbox))
    relay()
    assert (len(sms_outbox), len(email_outbox)) == (before[0] + 1, before[1])
    notice = sms_outbox[-1]
    assert notice.to == user.phone and "ajoutée" in notice.message
    assert "awa" not in notice.message and len(notice.message) <= 160


@pytest.mark.parametrize("action", ["change", "removal"])
def test_holder_is_told_by_sms_and_at_the_old_address(
    client, user, sms_outbox, email_outbox, action
):
    give_email(user)
    if action == "change":
        post(client, VERIFY_EMAIL_URL, link(client, NEW_EMAIL))
    else:
        post(client, REMOVE_URL, confirmation(client))
    before = (len(sms_outbox), len(email_outbox))
    relay()
    assert (len(sms_outbox), len(email_outbox)) == (before[0] + 1, before[1] + 1)
    assert email_outbox[-1].to == EMAIL
    word = "modifiée" if action == "change" else "retirée"
    assert word in sms_outbox[-1].message and word in email_outbox[-1].text
    assert "mariama" not in email_outbox[-1].text
    from apps.accounts.models import EmailChange

    assert EmailChange.objects.get().previous_email is None  # effacée après l'envoi


def test_events_carry_identifiers_only(client, user, email_outbox):
    give_email(user)
    post(client, VERIFY_EMAIL_URL, link(client, NEW_EMAIL))
    payload = OutboxEvent.objects.get(event_type="account.email_changed").payload
    assert set(payload) == {"version", "notice_id"}


# ------------------------------------------------------------- unicité


def test_taken_address_is_not_revealed(client, user, email_outbox):
    holder = give_email(member())
    proof = confirmation(client)
    response = start_link(client, "AWA@example.com", proof)
    assert response.status_code == 202
    assert set(response.json()) == {"challenge_id", "expires_in"}
    # La boîte, elle, est prévenue ; aucun code ne part.
    (mail,) = email_outbox
    assert "déjà" in mail.text and not any(char.isdigit() for char in mail.text.split("224")[-1])
    body = {"challenge_id": response.json()["challenge_id"], "code": "123456"}
    refused = post(client, VERIFY_EMAIL_URL, body)
    assert (refused.status_code, refused.json()["code"]) == (400, "invalid_code")
    assert reload(holder).email == EMAIL and reload(user).email is None


def test_second_account_to_verify_the_same_address_is_refused_like_a_wrong_code(
    client, api_client, user, email_outbox
):
    first = link(client)
    other_user = member()
    other = sign_in(type(api_client)(), other_user)
    second = link(other)
    assert post(client, VERIFY_EMAIL_URL, first).status_code == 200
    response = post(other, VERIFY_EMAIL_URL, second)
    assert (response.status_code, response.json()["code"]) == (400, "invalid_code")
    assert reload(other_user).email is None


def test_verification_code_has_three_attempts_and_is_single_use(client, email_outbox):
    proof = link(client)
    bad = {**proof, "code": wrong_code(proof["code"])}
    for _ in range(3):
        assert post(client, VERIFY_EMAIL_URL, bad).status_code == 400
    assert post(client, VERIFY_EMAIL_URL, proof).status_code == 400
    forget_quotas()
    proof = link(client)
    assert post(client, VERIFY_EMAIL_URL, proof).status_code == 200
    assert post(client, VERIFY_EMAIL_URL, proof).status_code == 400


def test_a_new_verification_cancels_the_older_ones(client, user, email_outbox):
    older = link(client)
    newer = link(client, NEW_EMAIL)
    assert post(client, VERIFY_EMAIL_URL, newer).status_code == 200
    assert post(client, VERIFY_EMAIL_URL, older).status_code == 400
    assert reload(user).email == NEW_EMAIL


# ------------------------------------------------------------- comptes internes


def test_team_accounts_cannot_add_an_address(api_client, email_outbox):
    client = sign_in(api_client, ModeratorFactory(verified=True))
    proof = confirmation(client)
    response = start_link(client, EMAIL, proof)
    assert (response.status_code, response.json()["code"]) == (403, "email_not_allowed")
    assert email_outbox == []
    assert AdminOtpIssue.objects.count() == 0


def test_promoted_team_account_cannot_use_its_address_to_confirm(api_client):
    staff = give_email(ModeratorFactory(verified=True))
    client = sign_in(api_client, staff)
    response = post(client, CONFIRM_URL, {"channel": "email"})
    assert (response.status_code, response.json()["code"]) == (403, "email_not_allowed")


# ------------------------------------------------------------- canal éteint


def test_api_says_which_channels_are_open(api_client, settings):
    tasks.otp_worker_heartbeat.apply()
    tasks.email_worker_heartbeat.apply()
    assert api_client.get(CHANNELS_URL).json() == {"sms": True, "email": True}
    settings.EMAIL_PROVIDER = ""
    settings.SMS_PROVIDERS = []
    assert api_client.get(CHANNELS_URL).json() == {"sms": False, "email": False}


def test_adding_is_refused_while_the_channel_is_off(client, user, settings, sms_outbox):
    settings.EMAIL_PROVIDER = ""
    proof = confirmation(client)
    response = start_link(client, EMAIL, proof)
    assert (response.status_code, response.json()["code"]) == (409, "email_channel_disabled")


def test_removal_works_while_the_channel_is_off(client, user, settings, sms_outbox):
    give_email(user)
    settings.EMAIL_PROVIDER = ""
    assert post(client, REMOVE_URL, confirmation(client)).status_code == 204
    relay()
    assert "retirée" in sms_outbox[-1].message
    from apps.accounts.models import EmailChange

    assert EmailChange.objects.get().previous_email is None


def test_unsent_verification_code_is_discarded(client, sms_outbox, settings):
    settings.OTP_SMS_RETRY_DELAY = 0
    proof = confirmation(client)
    InMemoryEmailSender.failure = EmailTemporaryError("panne")
    response = start_link(client, EMAIL, proof)
    assert response.status_code == 202
    from apps.core.redis_client import get_redis

    assert get_redis().keys("otp:code:account:*") == []


# ------------------------------------------------------------- quotas e-mail


def test_one_address_cannot_be_flooded(client, email_outbox, settings):
    settings.EMAIL_LINK_ADDRESS_DAILY_LIMIT = 2  # adresse pas encore vérifiée
    for _ in range(3):
        forget_quotas()
        assert start_link(client, EMAIL).status_code == 202  # réponse inchangée
    assert len(email_outbox) == 2


@pytest.mark.parametrize("name", ["EMAIL_IP_HOURLY_LIMIT", "EMAIL_ACCOUNT_GLOBAL_DAILY_LIMIT"])
def test_ip_and_global_email_quotas(client, email_outbox, settings, name):
    setattr(settings, name, 1)
    assert start_link(client, EMAIL).status_code == 202
    assert start_link(client, NEW_EMAIL).status_code == 202
    assert len(email_outbox) == 1


def test_broker_outage_is_unavailable_and_keeps_no_code(client, monkeypatch):
    from apps.core.redis_client import get_redis

    def fail(*args, **kwargs):
        raise OSError("broker")

    monkeypatch.setattr(tasks.send_account_code, "apply_async", fail)
    response = post(client, CONFIRM_URL, {})
    assert (response.status_code, response.json()["code"]) == (503, "otp_unavailable")
    assert get_redis().keys("otp:code:account:*") == []
