"""Suspension et réactivation d'un compte (BE-067, F-105)."""

import pytest
import redis
from django.utils import timezone

from apps.accounts import otp, services, team_services
from apps.accounts.errors import (
    AccountAnonymizedError,
    AccountNotFoundError,
    OwnAccountError,
    TeamForbiddenError,
)
from apps.accounts.models import Device, User
from apps.core.models import AuditEntry, OutboxEvent, SmsLog
from apps.core.notifications.models import DeviceToken

from .factories import UserFactory
from .otp_helpers import OTHER_DEVICE, PHONE, issue_code, verify_otp
from .session_helpers import bearer, list_devices, login, refresh

pytestmark = pytest.mark.django_db

REASON = "Signalements répétés : fausses annonces."
BASE = "/api/v1/backoffice/accounts/"


def moderator(**extra):
    return UserFactory(role=User.Role.MODERATOR, is_staff=True, verified=True, **extra)


def admin(**extra):
    return UserFactory(role=User.Role.ADMIN, is_staff=True, verified=True, **extra)


def member():
    """Compte du public, connectable avec PHONE."""
    return UserFactory(phone=PHONE, verified=True)


def suspend(actor, user, reason=REASON):
    return team_services.suspend_account(actor, user.pk, reason=reason)


def reactivate(actor, user, reason="Vérifié au téléphone."):
    return team_services.reactivate_account(actor, user.pk, reason=reason)


def fresh(user):
    return User.objects.get(pk=user.pk)


def test_suspending_kills_every_session_and_access_token(api_client, sms_outbox):
    user = member()
    first = login(api_client, sms_outbox)
    second = login(api_client, sms_outbox, device_id=OTHER_DEVICE)

    suspend(moderator(), user)

    assert not fresh(user).is_active
    assert not Device.objects.filter(user=user, revoked_at__isnull=True).exists()
    for tokens in (first, second):
        assert list_devices(api_client, tokens["access"]).status_code == 401
        assert refresh(api_client, tokens["refresh"]).status_code == 401


def test_a_suspended_account_is_told_only_after_proving_the_number(api_client, sms_outbox):
    user = member()
    suspend(moderator(), user)

    code = issue_code(api_client, sms_outbox)
    response = verify_otp(api_client, code)

    assert response.status_code == 403
    assert response.json() == {
        "code": "account_disabled",
        "message": "Ce compte est désactivé. Contactez le support.",
        "details": {},
    }
    assert not Device.objects.filter(user=user, revoked_at__isnull=True).exists()


def test_an_unproven_caller_learns_nothing_about_a_suspension(api_client, sms_outbox):
    suspend(moderator(), member())

    asked = api_client.post("/api/v1/auth/otp/", {"phone": PHONE}, format="json")
    wrong = verify_otp(api_client, "000000", challenge_id=asked.json()["challenge_id"])

    assert (asked.status_code, wrong.status_code) == (202, 401)
    assert wrong.json()["code"] == "invalid_otp"


def test_codes_pending_at_suspension_cannot_be_used(api_client, sms_outbox):
    user = member()
    sms_code = issue_code(api_client, sms_outbox)
    issuer = admin(is_superuser=True)
    team_code = services.issue_admin_otp(issuer, PHONE, "Pas de SMS reçu").code

    suspend(moderator(), user)
    reactivate(moderator(), user)

    assert verify_otp(api_client, sms_code).status_code == 401
    assert verify_otp(api_client, team_code, challenge_id=None).status_code == 401


def test_no_sms_nor_notification_is_sent_and_the_push_token_is_removed(api_client, sms_outbox):
    user = member()
    login(api_client, sms_outbox)
    device = Device.objects.get(user=user)
    DeviceToken.objects.create(
        user_id=user.pk,
        device_pk=device.pk,
        token="jeton-push",
        token_hash="h" * 64,
        registered_at=timezone.now(),
    )
    sent, logged = len(sms_outbox), SmsLog.objects.count()

    suspend(moderator(), user)
    reactivate(moderator(), user)

    assert (len(sms_outbox), SmsLog.objects.count()) == (sent, logged)
    assert not OutboxEvent.objects.filter(event_type="notification.requested").exists()
    assert not DeviceToken.objects.exists()


def test_reactivation_allows_a_new_login_but_no_old_session(api_client, sms_outbox):
    user = member()
    old = login(api_client, sms_outbox)
    suspend(moderator(), user)

    reactivate(moderator(), user)

    assert fresh(user).is_active
    assert list_devices(api_client, old["access"]).status_code == 401
    assert refresh(api_client, old["refresh"]).status_code == 401
    assert login(api_client, sms_outbox)["access"]


def test_each_change_is_journalled_once_with_its_author_and_reason():
    user, actor = member(), moderator()

    suspend(actor, user, "Fraude signalée au 622 12 34 56")
    suspend(actor, user)
    reactivate(actor, user)
    reactivate(actor, user)

    rows = list(AuditEntry.objects.order_by("pk"))
    assert [row.action for row in rows] == ["account.suspended", "account.reactivated"]
    assert {(row.actor_id, row.target_type, row.target_id) for row in rows} == {
        (actor.pk, "account", user.pk)
    }
    assert "622" not in rows[0].reason and "12 34 56" not in rows[0].reason
    assert rows[1].reason == "Vérifié au téléphone."


@pytest.mark.parametrize("reason", ["", "   "])
def test_a_reason_is_required(reason):
    user = member()
    with pytest.raises(ValueError, match="motif"):
        suspend(moderator(), user, reason)
    assert fresh(user).is_active and not AuditEntry.objects.exists()


@pytest.mark.parametrize("role", [User.Role.CLIENT, User.Role.PRO, User.Role.AMBASSADOR])
def test_the_public_cannot_suspend(role):
    target = UserFactory()
    with pytest.raises(TeamForbiddenError):
        suspend(UserFactory(role=role), target)
    assert fresh(target).is_active


def test_a_staff_flag_without_a_team_role_is_not_enough():
    with pytest.raises(TeamForbiddenError):
        suspend(UserFactory(is_staff=True), UserFactory())


def test_a_suspended_moderator_cannot_act_any_more():
    actor = moderator()
    User.objects.filter(pk=actor.pk).update(is_active=False)
    with pytest.raises(TeamForbiddenError):
        suspend(actor, UserFactory())


@pytest.mark.parametrize("role", [User.Role.MODERATOR, User.Role.ADMIN])
def test_only_an_administrator_suspends_the_team(role):
    target = UserFactory(role=role, is_staff=True)
    with pytest.raises(AccountNotFoundError):
        suspend(moderator(), target)
    assert fresh(target).is_active

    suspend(admin(), target)

    assert not fresh(target).is_active


def test_nobody_suspends_or_reactivates_himself():
    for actor in (moderator(), admin()):
        with pytest.raises(OwnAccountError):
            suspend(actor, actor)
        with pytest.raises(OwnAccountError):
            reactivate(actor, actor)
        assert fresh(actor).is_active


def test_an_anonymized_account_is_never_reactivated():
    user = UserFactory()
    services.anonymize_account(user)
    for operation in (suspend, reactivate):
        with pytest.raises(AccountAnonymizedError):
            operation(admin(), user)
    assert not fresh(user).is_active and not AuditEntry.objects.exists()


def test_an_unknown_account_is_not_found():
    with pytest.raises(AccountNotFoundError):
        team_services.suspend_account(moderator(), 10**9, reason=REASON)


# ------------------------------------------------------------------------------- API
def post(client, actor_tokens, user_pk, verb, body):
    return client.post(
        f"{BASE}{user_pk}/{verb}/", body, format="json", **bearer(actor_tokens["access"])
    )


def test_the_api_suspends_and_reactivates(api_client):
    actor, user = moderator(), UserFactory()
    api_client.force_authenticate(actor)

    suspended = api_client.post(f"{BASE}{user.pk}/suspend/", {"reason": REASON}, format="json")
    assert suspended.status_code == 200
    assert suspended.json()["is_active"] is False
    assert REASON not in suspended.content.decode()

    back = api_client.post(f"{BASE}{user.pk}/reactivate/", {"reason": "Erreur."}, format="json")
    assert (back.status_code, back.json()["is_active"]) == (200, True)


@pytest.mark.parametrize("body", [{}, {"reason": ""}, {"reason": "ok", "is_active": True}])
def test_the_api_refuses_an_invalid_body(api_client, body):
    user = UserFactory()
    api_client.force_authenticate(moderator())
    response = api_client.post(f"{BASE}{user.pk}/suspend/", body, format="json")
    assert (response.status_code, response.json()["code"]) == (400, "validation_error")
    assert fresh(user).is_active


def test_the_api_answers_the_same_for_a_forbidden_and_an_unknown_target(api_client):
    api_client.force_authenticate(moderator())
    forbidden = api_client.post(f"{BASE}{admin().pk}/suspend/", {"reason": "x"}, format="json")
    unknown = api_client.post(f"{BASE}999999999/suspend/", {"reason": "x"}, format="json")
    assert forbidden.status_code == unknown.status_code == 404
    assert forbidden.json() == unknown.json()


def test_the_api_is_closed_to_the_public(api_client):
    target = UserFactory()
    url = f"{BASE}{target.pk}/suspend/"
    assert api_client.post(url, {"reason": "x"}, format="json").status_code == 401
    api_client.force_authenticate(UserFactory(role=User.Role.PRO))
    assert api_client.post(url, {"reason": "x"}, format="json").status_code == 403


def test_a_token_issued_before_the_suspension_of_a_moderator_is_useless(api_client, sms_outbox):
    actor = moderator(phone=PHONE)
    tokens = login(api_client, sms_outbox)
    suspend(admin(), actor)

    response = post(api_client, tokens, UserFactory().pk, "suspend", {"reason": "x"})

    assert response.status_code == 401


def test_a_redis_outage_does_not_stop_a_suspension(monkeypatch, caplog):
    def broken(*args):
        raise redis.ConnectionError

    monkeypatch.setattr(otp, "discard_all", broken)
    user = member()

    suspend(moderator(), user)

    assert not fresh(user).is_active
    assert "otp_discard_failed" in caplog.messages
