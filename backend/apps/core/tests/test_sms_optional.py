"""Démarrage et fonctionnement sans fournisseur SMS (BE-014-b)."""

import pytest
from django.core.exceptions import ImproperlyConfigured

from apps.core.models import SmsLog
from apps.core.sms import SmsDeliveryError, SmsStatus
from apps.core.sms_service import refresh_sms_status, send_sms
from apps.core.tests.factories import SmsLogFactory
from apps.core.tests.prod_env import boot_prod, import_prod

S3_ENV = {
    "S3_BUCKET": "boutik224-media",
    "S3_REGION": "eu-west-3",
    "S3_ACCESS_KEY_ID": "AKIAEXAMPLEPROD",
    "S3_SECRET_ACCESS_KEY": "prod-secret-not-a-real-secret",
    "MEDIA_PUBLIC_BASE_URL": "https://media.boutik224.example",
}
WARNING = "sms_no_provider_configured"


# ------------------------------------------------------------------ démarrage
@pytest.mark.parametrize("flag", [None, "false", "0", "", "peut-etre"])
@pytest.mark.parametrize("providers", [None, ""])
def test_without_the_opt_in_a_provider_is_still_required(monkeypatch, flag, providers):
    with pytest.raises(ImproperlyConfigured, match="SMS_PROVIDERS"):
        import_prod(monkeypatch, SMS_ALLOW_NO_PROVIDER=flag, SMS_PROVIDERS=providers)


@pytest.mark.parametrize("providers", [None, "", " , "])
def test_opt_in_allows_starting_without_any_provider(monkeypatch, providers):
    prod = import_prod(monkeypatch, SMS_ALLOW_NO_PROVIDER="true", SMS_PROVIDERS=providers)

    assert prod.SMS_PROVIDERS == []


@pytest.mark.parametrize(
    "overrides,match",
    [
        ({"SMS_PROVIDERS": "dev_file"}, "dev_file"),
        ({"SMS_PROVIDERS": "memory"}, "memory"),
        ({"SMS_PROVIDERS": "aggregator,inconnu"}, "inconnu"),
        ({"SMS_AGGREGATOR_API_KEY": None}, "SMS_AGGREGATOR_API_KEY"),
        ({"SMS_AGGREGATOR_BASE_URL": "http://agg.example.test"}, "https"),
        ({"SMS_PROVIDERS": "operator", "SMS_OPERATOR_BASE_URL": None}, "SMS_OPERATOR_BASE_URL"),
    ],
)
def test_opt_in_does_not_excuse_a_bad_declaration(monkeypatch, overrides, match):
    for name in ("SMS_OPERATOR_BASE_URL", "SMS_OPERATOR_API_KEY", "SMS_OPERATOR_SENDER_ID"):
        monkeypatch.delenv(name, raising=False)

    with pytest.raises(ImproperlyConfigured, match=match):
        import_prod(monkeypatch, SMS_ALLOW_NO_PROVIDER="true", **overrides)


def test_opt_in_is_off_by_default(settings):
    assert settings.SMS_ALLOW_NO_PROVIDER is False


def test_real_startup_without_provider_logs_a_clear_warning():
    result = boot_prod(**S3_ENV, SMS_ALLOW_NO_PROVIDER="true", SMS_PROVIDERS="")

    assert result.returncode == 0, result.stderr
    output = result.stdout + result.stderr
    assert WARNING in output and "WARNING" in output


def test_real_startup_with_a_provider_does_not_warn():
    result = boot_prod(**S3_ENV, SMS_ALLOW_NO_PROVIDER="true")

    assert result.returncode == 0, result.stderr
    assert WARNING not in result.stdout + result.stderr


# ------------------------------------------------------------------ autres usages de l'envoi
@pytest.mark.django_db
def test_send_sms_without_provider_fails_with_a_typed_error_and_is_journalized(settings):
    settings.SMS_PROVIDERS = []

    with pytest.raises(SmsDeliveryError) as error:
        send_sms("+224622123456", "texte", purpose="campaign")

    assert error.value.error_type == "not_configured"
    log = SmsLog.objects.get()
    assert (log.status, log.error_type, log.provider) == ("failed", "not_configured", "")


@pytest.mark.django_db
def test_status_refresh_without_provider_leaves_the_log_unchanged(settings):
    settings.SMS_PROVIDERS = []
    settings.SMS_AGGREGATOR_BASE_URL = ""
    log = SmsLogFactory(provider="aggregator", provider_message_id="abc", status="sent")

    assert refresh_sms_status(log) == SmsStatus.SENT
