"""Constats de la QA sur l'écran de génération (BE-014-b) : m1 à m4 et M2."""

from datetime import timedelta
from pathlib import Path

import pytest
from django.contrib.staticfiles import finders
from django.utils import timezone
from freezegun import freeze_time

from apps.accounts import services
from apps.accounts.errors import AdminOtpBusyError, AdminOtpRefusedError
from apps.accounts.models import AdminOtpIssue, User
from apps.core.redis_client import get_redis

from .admin_otp_helpers import REASON, grant, make_issuer
from .factories import UserFactory
from .otp_helpers import PHONE, request_otp, stored_entry, verify_otp
from .test_admin_otp_admin import (
    _SHOWN_CODE,
    form_data,
    generate_url,
    logged_in,
    shown_code,
    submit,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def staff():
    return logged_in(grant(make_issuer(), "view_adminotpissue"))


def issue(actor, phone=PHONE):
    return services.issue_admin_otp(actor, phone, REASON)


# ------------------------------------------------------------ M2 : un GET ne génère rien
def test_a_get_with_every_valid_field_generates_nothing(staff):
    data = form_data(staff)

    response = staff.get(generate_url(), data)

    assert response.status_code == 200
    assert not _SHOWN_CODE.search(response.content.decode())
    assert stored_entry() == {} and not AdminOtpIssue.objects.exists()


# ------------------------------------------------------------ m1 : deux membres à la fois
def test_another_member_cannot_replace_a_code_just_generated(api_client):
    first = issue(make_issuer())

    with pytest.raises(AdminOtpBusyError) as error:
        issue(make_issuer())

    assert 0 < error.value.retry_after <= services.ADMIN_OTP_RESERVATION_SECONDS
    assert AdminOtpIssue.objects.latest("pk").outcome == AdminOtpIssue.Outcome.REFUSED_BUSY
    assert verify_otp(api_client, first.code).status_code == 200


def test_the_same_member_can_regenerate_and_is_told_the_previous_code_is_dead():
    member = make_issuer()

    assert issue(member).replaced is False
    assert issue(member).replaced is True


def test_another_member_can_replace_after_the_reservation_and_is_warned():
    issue(make_issuer())
    get_redis().delete(*get_redis().keys("otp:admin:number:*"))  # réservation expirée

    assert issue(make_issuer()).replaced is True


def test_an_sms_code_is_not_reported_as_a_replaced_admin_code(api_client, sms_outbox):
    request_otp(api_client)

    assert issue(make_issuer()).replaced is False


def test_the_page_warns_about_the_replaced_code(staff):
    assert "n'est plus valable" not in submit(staff).content.decode()

    assert "n'est plus valable" in submit(staff).content.decode()


def test_the_page_reports_a_colleague_generation(staff):
    issue(make_issuer())

    body = submit(staff).content.decode()

    assert "autre membre" in body and not _SHOWN_CODE.search(body)


# ------------------------------------------------------------ m2 : double clic
def test_the_form_disables_its_button_after_the_first_submit(staff):
    body = staff.get(generate_url()).content.decode()

    assert "accounts/admin_otp_submit_once.js" in body
    script = finders.find("accounts/admin_otp_submit_once.js")
    assert script and "disabled = true" in Path(script).read_text(encoding="utf-8")


# ------------------------------------------------------------ m3 : renvoi tardif
def test_a_form_resent_after_the_claim_window_generates_nothing(staff):
    data = form_data(staff)
    first = shown_code(staff.post(generate_url(), data))
    entry = stored_entry()
    later = timezone.now() + timedelta(seconds=services.ADMIN_FORM_CLAIM_SECONDS + 5)
    for key in get_redis().keys("otp:admin:*"):
        get_redis().delete(key)  # les clés Redis ont expiré

    with freeze_time(later):
        staff.force_login(User.objects.get(is_staff=True))  # la session, elle, dure des jours
        response = staff.post(generate_url(), data)

    body = response.content.decode()
    assert "a expiré" in body and first not in body and not _SHOWN_CODE.search(body)
    assert stored_entry() == entry
    assert AdminOtpIssue.objects.count() == 1


def test_an_expired_form_is_replaced_by_a_usable_one(staff):
    data = {**form_data(staff), "submission_id": "falsifie"}

    response = staff.post(generate_url(), data)
    renewed = response.context["form"]["submission_id"].value()

    assert renewed != "falsifie"
    assert shown_code(staff.post(generate_url(), {**data, "submission_id": renewed}))


# ------------------------------------------------------------ m4 : refus par le rôle seul
@pytest.mark.parametrize("role", [User.Role.MODERATOR, User.Role.ADMIN])
def test_a_staff_role_alone_refuses_generation(role):
    user = UserFactory(phone=PHONE)
    User.objects.filter(pk=user.pk).update(role=role)  # sans is_staff : écriture directe

    with pytest.raises(AdminOtpRefusedError):
        issue(make_issuer())


@pytest.mark.parametrize("role", [User.Role.MODERATOR, User.Role.ADMIN])
def test_a_staff_role_alone_refuses_an_admin_code_at_verification(api_client, role):
    user = UserFactory(phone=PHONE)
    issued = issue(make_issuer())
    User.objects.filter(pk=user.pk).update(role=role)

    assert verify_otp(api_client, issued.code).status_code == 401
