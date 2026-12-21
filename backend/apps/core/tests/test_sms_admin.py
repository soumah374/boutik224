"""Admin SmsLog : lecture seule."""

import pytest
from django.contrib import admin
from django.test import RequestFactory
from django.urls import reverse

from apps.accounts.models import User
from apps.core.crypto import blind_index
from apps.core.models import SmsLog

pytestmark = pytest.mark.django_db


@pytest.fixture
def log():
    return SmsLog.objects.create(
        purpose="otp",
        provider="aggregator",
        provider_message_id="agg-1",
        status="sent",
        recipient_hash=blind_index("+224622123456"),
        recipient_hint="**56",
        attempts=[{"provider": "aggregator", "outcome": "success"}],
    )


@pytest.fixture
def staff_client(client):
    user = User.objects.create_superuser("+224622000001", password="x-test-password-1")
    client.force_login(user)
    return client


def test_sms_log_is_registered_and_read_only(log):
    model_admin = admin.site._registry[SmsLog]
    request = RequestFactory().get("/")
    request.user = User.objects.create_superuser("+224622000002", password="x-test-password-1")
    assert not model_admin.has_add_permission(request)
    assert not model_admin.has_change_permission(request, log)
    assert not model_admin.has_delete_permission(request, log)


def test_changelist_and_detail_render_without_recipient_data(staff_client, log):
    listing = staff_client.get(reverse("admin:core_smslog_changelist"))
    assert listing.status_code == 200
    detail = staff_client.get(reverse("admin:core_smslog_change", args=[log.pk]))
    assert detail.status_code == 200
    assert "622123456" not in detail.content.decode()
    assert "**56" in detail.content.decode()


def test_post_to_detail_is_refused(staff_client, log):
    response = staff_client.post(
        reverse("admin:core_smslog_change", args=[log.pk]), {"status": "failed"}
    )
    assert response.status_code == 403
    log.refresh_from_db()
    assert log.status == "sent"
