"""Écran d'administration : générer un code OTP (BE-014-b)."""

import logging
import re

import pytest
from django.contrib import admin
from django.contrib.sessions.models import Session
from django.db.models import ProtectedError
from django.test import Client
from django.urls import reverse

from apps.accounts.models import AdminOtpIssue
from apps.core.models import OutboxEvent
from apps.core.tests.log_helpers import records_text, without_noise

from .admin_otp_helpers import REASON, grant, make_issuer, make_staff
from .factories import UserFactory
from .otp_helpers import PHONE, all_redis_content, team_entry, verify_otp

pytestmark = pytest.mark.django_db

_SHOWN_CODE = re.compile(r'id="otp-code"[^>]*>\s*(\d{6})\s*<')


def generate_url():
    return reverse("admin:accounts_adminotpissue_generate")


def changelist_url():
    return reverse("admin:accounts_adminotpissue_changelist")


def logged_in(user, **kwargs):
    client = Client(**kwargs)
    client.force_login(user)
    return client


@pytest.fixture
def issuer():
    return grant(make_issuer(), "view_adminotpissue")


@pytest.fixture
def staff(issuer):
    return logged_in(issuer)


def form_data(client, phone=PHONE, reason=REASON, **extra):
    page = client.get(generate_url())
    assert page.status_code == 200
    token = page.context["form"]["submission_id"].value()
    return {"phone": phone, "reason": reason, "submission_id": str(token), **extra}


def submit(client, **kwargs):
    return client.post(generate_url(), form_data(client, **kwargs))


def shown_code(response) -> str:
    match = _SHOWN_CODE.search(response.content.decode())
    assert match, "aucun code affiché"
    return match.group(1)


# ---------------------------------------------------------------------------- accès
def test_anonymous_and_non_staff_are_sent_to_the_login_page():
    for client in (Client(), logged_in(UserFactory())):
        for response in (client.get(generate_url()), client.post(generate_url(), {})):
            assert response.status_code == 302
            assert reverse("admin:login") in response["Location"]


@pytest.mark.parametrize("permissions", [(), ("view_adminotpissue",)], ids=["aucune", "lecture"])
def test_staff_without_the_permission_gets_403_on_display_and_submit(permissions):
    client = logged_in(make_staff(*permissions))

    assert client.get(generate_url()).status_code == 403
    response = client.post(
        generate_url(),
        {"phone": PHONE, "reason": REASON, "submission_id": "0b6f3c1e-8a52-4d0a-9c1b-2f7e5a4d9c11"},
    )
    assert response.status_code == 403
    assert team_entry() == {} and not AdminOtpIssue.objects.exists()


def test_superuser_has_access():
    user = UserFactory(role="admin", is_staff=True, is_superuser=True)

    assert logged_in(user).get(generate_url()).status_code == 200


def test_button_is_offered_only_with_the_permission(staff):
    assert generate_url() in staff.get(changelist_url()).content.decode()
    reader = logged_in(make_staff("view_adminotpissue"))
    assert generate_url() not in reader.get(changelist_url()).content.decode()


def test_submission_without_csrf_token_is_rejected(issuer):
    client = logged_in(issuer, enforce_csrf_checks=True)

    response = submit(client)

    assert response.status_code == 403
    assert team_entry() == {} and not AdminOtpIssue.objects.exists()


def test_submission_with_csrf_token_succeeds(issuer):
    client = logged_in(issuer, enforce_csrf_checks=True)
    data = form_data(client)
    data["csrfmiddlewaretoken"] = client.cookies["csrftoken"].value

    assert client.post(generate_url(), data).status_code == 200


def test_get_never_generates_a_code(staff):
    staff.get(generate_url(), {"phone": PHONE, "reason": REASON})

    assert team_entry() == {} and not AdminOtpIssue.objects.exists()


# --------------------------------------------------------------------------- nominal
def test_code_is_shown_once_and_accepted_by_the_api(staff, api_client, sms_outbox):
    response = submit(staff, phone="622 12 34 56")

    assert response.status_code == 200
    code = shown_code(response)
    assert "no-store" in response["Cache-Control"]
    body = response.content.decode()
    assert PHONE in body and "5 minutes" in body
    assert sms_outbox == []
    assert verify_otp(api_client, code).status_code == 200


def test_form_is_in_french_and_not_cached(staff):
    response = staff.get(generate_url())

    body = response.content.decode()
    assert "Générer un code de connexion" in body
    assert "Numéro de téléphone" in body and "Motif" in body
    assert "no-store" in response["Cache-Control"]


def test_code_is_nowhere_but_in_the_post_response(staff, caplog):
    caplog.set_level(logging.DEBUG)

    response = submit(staff)
    code = shown_code(response)

    logged = records_text(caplog.records)
    assert code not in logged and "622123456" not in logged
    assert all(code not in str(s.get_decoded()) for s in Session.objects.all())
    assert all(code not in str(v.value) for v in staff.cookies.values())
    assert code not in without_noise(str(list(AdminOtpIssue.objects.values())))
    assert code not in all_redis_content()
    assert not OutboxEvent.objects.exists()
    assert "Location" not in response
    for url in (generate_url(), changelist_url()):
        assert code not in staff.get(url).content.decode()


def test_resubmitting_the_same_form_neither_shows_nor_replaces_the_code(staff):
    """Recharger la page (re-POST du navigateur) : pas de réaffichage, pas de nouveau code."""
    data = form_data(staff)
    first = staff.post(generate_url(), data)
    entry = team_entry()

    second = staff.post(generate_url(), data, follow=True)

    assert shown_code(first) not in second.content.decode()
    assert second.redirect_chain == [(generate_url(), 302)]
    assert "déjà été envoyé" in second.content.decode()
    assert team_entry() == entry
    assert AdminOtpIssue.objects.count() == 1


# ---------------------------------------------------------------------------- erreurs
@pytest.mark.parametrize(
    "data,expected",
    [
        ({"phone": "12"}, "Numéro de téléphone invalide"),
        ({"reason": ""}, "Ce champ est obligatoire"),
        ({"reason": "   "}, "Ce champ est obligatoire"),
        ({"submission_id": "x"}, "Ce formulaire a expiré"),
    ],
)
def test_invalid_input_is_reported_and_generates_nothing(staff, data, expected):
    payload = {**form_data(staff), **data}

    response = staff.post(generate_url(), payload)

    assert response.status_code == 200
    assert expected in response.content.decode()
    assert team_entry() == {} and not AdminOtpIssue.objects.exists()


def test_staff_target_is_refused_with_a_message(staff):
    UserFactory(phone=PHONE, is_staff=True)

    response = submit(staff)

    body = response.content.decode()
    assert response.status_code == 200
    assert "Génération impossible pour ce numéro" in body
    assert not _SHOWN_CODE.search(body)
    assert team_entry() == {}


def test_quota_is_reported(staff, settings):
    settings.ADMIN_OTP_LIMIT = 1
    submit(staff)

    body = submit(staff, phone="622 00 00 01").content.decode()

    assert "Trop de codes générés" in body and not _SHOWN_CODE.search(body)


def test_redis_outage_is_reported(staff, monkeypatch):
    import redis

    def broken(*args, **kwargs):
        raise redis.ConnectionError("down")

    monkeypatch.setattr("apps.accounts.otp.store_team_code", broken)

    body = submit(staff).content.decode()

    assert "momentanément impossible" in body and not _SHOWN_CODE.search(body)


# ------------------------------------------------------------------------ trace
def test_trace_is_read_only(staff, issuer, rf):
    submit(staff)
    trace = AdminOtpIssue.objects.get()
    model_admin = admin.site._registry[AdminOtpIssue]
    request = rf.get("/")
    request.user = UserFactory(role="admin", is_staff=True, is_superuser=True)

    assert not model_admin.has_add_permission(request)
    assert not model_admin.has_change_permission(request, trace)
    assert not model_admin.has_delete_permission(request, trace)
    root = logged_in(request.user)
    change = reverse("admin:accounts_adminotpissue_change", args=[trace.pk])
    delete = reverse("admin:accounts_adminotpissue_delete", args=[trace.pk])
    add = reverse("admin:accounts_adminotpissue_add")
    assert root.get(change).status_code == 200
    assert root.post(change, {"reason": "autre"}).status_code == 403
    assert root.post(delete, {"post": "yes"}).status_code == 403
    assert root.post(add, {}).status_code == 403
    root.post(changelist_url(), {"action": "delete_selected", "_selected_action": [trace.pk]})
    trace.refresh_from_db()
    assert trace.reason == REASON


def test_member_who_generated_codes_cannot_be_deleted(staff, issuer):
    submit(staff)

    with pytest.raises(ProtectedError):
        issuer.delete()


def test_changelist_shows_the_trace_and_searches_by_number(staff, issuer):
    submit(staff)

    body = staff.get(changelist_url()).content.decode()
    assert REASON in body and "**56" in body and "Code généré" in body
    assert f"#{issuer.pk}" in body and "622123456" not in body
    assert REASON in staff.get(changelist_url(), {"q": "622-12-34-56"}).content.decode()
    assert REASON not in staff.get(changelist_url(), {"q": "622 12 34 57"}).content.decode()
    assert staff.get(changelist_url(), {"q": "abc"}).status_code == 200


def test_changelist_has_no_n_plus_one(staff, issuer, django_assert_max_num_queries):
    for n in range(8):
        AdminOtpIssue.objects.create(
            actor=make_issuer(),
            recipient_hash="a" * 64,
            recipient_hint="**56",
            outcome=AdminOtpIssue.Outcome.GENERATED,
            reason=f"motif {n}",
        )

    with django_assert_max_num_queries(10):
        assert staff.get(changelist_url()).status_code == 200


def test_outage_before_the_form_is_claimed_is_reported(staff, monkeypatch):
    import redis

    def broken(*args, **kwargs):
        raise redis.ConnectionError("down")

    monkeypatch.setattr("apps.accounts.services.hit", broken)

    body = submit(staff).content.decode()

    assert "momentanément impossible" in body and not _SHOWN_CODE.search(body)
    assert team_entry() == {}
