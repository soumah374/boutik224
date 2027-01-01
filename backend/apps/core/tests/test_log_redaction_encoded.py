"""BE-007-a (M1) : numéros encodés dans les URL masqués dans les logs, sans faux positifs."""

import pytest
from django.test import Client

from apps.core.log_filters import PHONE_MASK, redact_text
from apps.core.tests.log_helpers import without_noise

from .log_helpers import console_capture, json_lines

ENCODED_PHONES = [
    "%2B224621234567",
    "%2b224621234567",
    "+224%20621%2023%2045%2067",
    "%2B224%20621%2023%2045%2067",
    "%2B224+621+23+45+67",
    "%2B224-621-23-45-67",
    "%2B224%2D621%2D23%2D45%2D67",
    "%2B224%2E621%2E23%2E45%2E67",
    "%252B224621234567",
    "%252B224%2520621%252023%252045%252067",
    "00224%20621%2023%2045%2067",
    "224%20621%2023%2045%2067",
    "%28%2B224%29%20621%2023%2045%2067",
    "%2B224%20621%20234%20567",
]

LOCAL_AFTER_ENCODED_SPACE = [
    "%20621234567",
    "%20621%2023%2045%2067",
    "621%2023%2045%2067",
    "621%2D23%2D45%2D67",
    "621%2E23%2E45%2E67",
]

OTHER_SEPARATORS = [
    "+224_621234567",
    "+224/621234567",
    "224 621 234 567",
    "+224\u200b621234567",
    "\u200b+224621234567",
]


@pytest.mark.parametrize("phone", ENCODED_PHONES + LOCAL_AFTER_ENCODED_SPACE + OTHER_SEPARATORS)
def test_encoded_phone_is_masked_in_url_text(phone):
    out = redact_text(f"GET /api/v1/search/?phone={phone}&page=2 HTTP/1.1")
    assert "621" not in out
    assert "234567" not in out
    assert PHONE_MASK in out
    assert "page=2" in out


@pytest.mark.parametrize("phone", ENCODED_PHONES[:3])
def test_encoded_phone_is_masked_in_path_segment(phone):
    out = redact_text(f"/api/v1/clients/{phone}/loyalty/")
    assert "621" not in out
    assert out.startswith("/api/v1/clients/") and out.endswith("/loyalty/")


@pytest.mark.parametrize(
    "text",
    [
        "GET /api/v1/shops/?q=pain%20frais&page=2",
        "GET /api/v1/listings/?price_max=%20150000&limit=20",
        "GET /api/v1/x/?amount=1500000&id=6212345678",  # 10 chiffres : pas un numéro
        "GET /api/v1/x/?cursor=cD02MjEyMzQ1Njc3&order=-created",
        "GET /api/v1/x/?cursor=abc621234567def",
        "GET /api/v1/x/?phone=%2B33612345678",  # indicatif non guinéen
        "GET /api/v1/x/?name=%C3%A9t%C3%A9&price=%2C2500",
        "amount=250 000 GNF le 12.03.2026",
        "montant 1 250 000 GNF",
        "id=1234567890123 ref=%2B2240",
    ],
)
def test_encoded_urls_without_phone_are_left_intact(text):
    assert redact_text(text) == text


def test_redaction_is_idempotent_on_encoded_phones():
    once = redact_text("?phone=%2B224%20621%2023%2045%2067&x=1")
    assert redact_text(once) == once


def test_no_decoding_of_control_characters():
    """Le masquage ne doit jamais décoder l'URL (injection de lignes via %0A)."""
    text = "GET /x?a=%0Afake-line%0D%0A&phone=%2B224621234567"
    out = redact_text(text)
    assert "%0A" in out and "\n" not in out


def test_django_request_log_masks_encoded_phone_in_query_string():
    logger, stream = console_capture("django.request")
    try:
        response = Client().post("/api/v1/health/?phone=%2B224621234567&q=a%20621%2023%2045%2067")
        assert response.status_code == 405  # force un avertissement django.request
    finally:
        logger.handlers = []
    raw = stream.getvalue()
    assert raw, "django.request aurait dû journaliser la requête refusée"
    assert "621234567" not in raw
    assert "621%2023" not in raw
    assert "%2B224621" not in raw
    # La chaîne de requête n'est plus journalisée du tout (BE-030).
    requests = [line["request"] for line in json_lines(stream) if "request" in line]
    assert requests and all("/api/v1/health/?[REDACTED]" in request for request in requests)


def test_django_server_access_line_masks_encoded_phone():
    logger, stream = console_capture("django.server")
    logger.info('"GET /api/v1/x/?phone=%2B224621234567 HTTP/1.1" 200 15')
    logger.info('"GET /api/v1/x/?phone=+224%20621%2023%2045%2067 HTTP/1.1" 200 15')
    out = without_noise(stream.getvalue())
    assert "621" not in out
    assert out.count("/api/v1/x/?[REDACTED]") == 2  # chaîne de requête retirée (BE-030)


def test_extra_and_args_with_encoded_urls_are_masked():
    logger, stream = console_capture("tests.encoded")
    logger.info("redirect %s", "/login?next=%2B224621234567", extra={"url": "/x?p=%2B224621234567"})
    assert "621234567" not in stream.getvalue()
