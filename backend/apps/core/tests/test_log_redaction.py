"""Filtre de logs : numéros de téléphone guinéens et jetons masqués (BE-007)."""

import pytest
from django.conf import settings

from .log_helpers import console_capture, json_lines

PHONE_FORMS = [
    "+224621234567",
    "+224 621 23 45 67",
    "+224-621-23-45-67",
    "+224.621.23.45.67",
    "+224 6 21 23 45 67",
    "00224621234567",
    "00224 621 23 45 67",
    "224621234567",
    "224 621 23 45 67",
    "621234567",
    "621 23 45 67",
    "621-23-45-67",
    "(+224) 621 23 45 67",
]

JWT = "eyJhbGciOiJIUzI1NiJ9.eyJ1c2VyX2lkIjoxfQ.c2lnbmF0dXJlLXBhcnQ"


@pytest.fixture
def capture():
    logger, stream = console_capture("tests.redaction")
    yield logger, stream
    logger.handlers = []


@pytest.mark.parametrize("phone", PHONE_FORMS)
def test_phone_is_masked_in_message(capture, phone):
    logger, stream = capture
    logger.info("Envoi du code au %s terminé", phone)
    out = stream.getvalue()
    digits = "".join(c for c in phone if c.isdigit())[-9:]
    assert digits not in out
    assert "terminé" in json_lines(stream)[0]["message"]


@pytest.mark.parametrize("phone", PHONE_FORMS)
def test_phone_is_masked_in_fstring_message(capture, phone):
    logger, stream = capture
    logger.warning(f"échec SMS vers {phone}")
    assert "621" not in json_lines(stream)[0]["message"]


def test_phone_is_masked_in_args_dict_and_extra(capture):
    logger, stream = capture
    logger.info(
        "contact %(who)s",
        {"who": "+224621234567"},
        extra={
            "phone": "621234567",  # clé sensible : masqué quelle que soit la valeur
            "note": "rappeler +224 622 11 22 33",
            "nested": {"numbers": ["+224623456789"], "msisdn": 622112233},
        },
    )
    out = stream.getvalue()
    for secret in ("621234567", "622 11 22 33", "623456789", "622112233"):
        assert secret not in out


def test_phone_is_masked_in_traceback(capture):
    logger, stream = capture
    try:
        raise ValueError("numéro invalide +224621234567")
    except ValueError:
        logger.exception("échec")
    data = json_lines(stream)[0]
    assert "621234567" not in stream.getvalue()
    assert "ValueError" in data["exc_info"]


@pytest.mark.parametrize(
    "text",
    [
        "montant=15000 GNF",
        "date 2024-12-20 10:30:45",
        "commande 1234567 payée",
        "montant 600 000 000 GNF",
        "id=42 prix 25000",
        "request 3f2b8a9c1d4e5f60718293a4b5c6d7e8",
    ],
)
def test_non_phone_numbers_are_left_alone(capture, text):
    logger, stream = capture
    logger.info(text)
    assert json_lines(stream)[0]["message"] == text


@pytest.mark.parametrize(
    "message, secret",
    [
        ("Authorization: Bearer abc123.def456", "abc123.def456"),
        ("header Authorization=Bearer abc123xyz", "abc123xyz"),
        (f"jeton {JWT} reçu", JWT),
        ("login password=hunter2 ok", "hunter2"),
        ("payload {'otp': '482913', 'x': 1}", "482913"),
        ('json {"token": "s3cr3tv4lue"}', "s3cr3tv4lue"),
        ("api_key=AKIA123456 utilisée", "AKIA123456"),
        ("refresh_token: r3fr3sh", "r3fr3sh"),
        ("client_secret=topsecret", "topsecret"),
    ],
)
def test_tokens_are_masked_in_message(capture, message, secret):
    logger, stream = capture
    logger.info(message)
    assert secret not in stream.getvalue()


def test_tokens_are_masked_in_extra_and_args(capture):
    logger, stream = capture
    logger.info(
        "appel %s",
        {"password": "hunter2", "ok": "visible"},
        extra={
            "token": "tok-123",
            "otp": "112233",
            "api_key": "key-xyz",
            "headers": {"Authorization": "Bearer zzz.yyy.xxx", "Accept": "json"},
            "items": [{"secret": "deep-secret"}],
        },
    )
    out = stream.getvalue()
    for secret in ("hunter2", "tok-123", "112233", "key-xyz", "zzz.yyy.xxx", "deep-secret"):
        assert secret not in out
    assert "visible" in out
    assert "json" in out


def test_redaction_is_idempotent_and_keeps_lazy_args(capture):
    logger, stream = capture
    logger.info("a %s b %d", "+224621234567", 7)
    message = json_lines(stream)[0]["message"]
    assert message.startswith("a ") and message.endswith(" b 7")


def test_every_configured_handler_has_the_redaction_filter():
    handlers = settings.LOGGING["handlers"]
    assert handlers
    for name, conf in handlers.items():
        assert "redact" in conf.get("filters", []), f"handler {name} sans filtre redact"
        assert conf.get("formatter") == "json", f"handler {name} non JSON"


def test_real_logging_of_phone_in_request_is_masked(api_client, settings):
    """Bout en bout : vue réelle qui logue un téléphone, via le middleware et l'URLconf."""
    settings.ROOT_URLCONF = "apps.core.tests.urls_observability"
    logger, stream = console_capture("apps.core.tests.urls_observability")
    try:
        response = api_client.get("/_test/log/", {"phone": "+224621234567"})
    finally:
        logger.handlers = []
    assert response.status_code == 200
    out = stream.getvalue()
    assert out, "la vue n'a rien logué"
    assert "621234567" not in out


@pytest.mark.parametrize(
    "url, secret",
    [
        ("postgres://boutik:s3cretpw@db:5432/boutik224", "s3cretpw"),
        ("amqp://guest:brokerpw@mq:5672//", "brokerpw"),
        ("redis://:redispw@redis:6379/0", "redispw"),
    ],
)
def test_credentials_in_connection_urls_are_masked(capture, url, secret):
    logger, stream = capture
    logger.error("connexion impossible : %s", url)
    out = stream.getvalue()
    assert secret not in out
    assert "@" in out  # l'hôte reste lisible pour le diagnostic
