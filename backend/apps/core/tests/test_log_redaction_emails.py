"""BE-014-a : aucune adresse e-mail en clair dans les logs ni dans les textes saisis."""

import pytest

from apps.core.log_filters import mask_free_text, redact_log_text, redact_text


@pytest.mark.parametrize(
    "text",
    [
        "envoi à awa.diallo@example.com refusé",
        "Recipient refused: <awa+x@sub.example.org>",
        "to=awa%40example.com",
        "AWA@EXAMPLE.COM.",
    ],
)
@pytest.mark.parametrize("redact", [redact_text, redact_log_text, mask_free_text])
def test_email_is_masked(redact, text):
    out = redact(text)
    assert "[EMAIL]" in out
    assert "awa" not in out.lower()


@pytest.mark.parametrize(
    "text",
    ["celery@worker1 prêt", "@register_handler", "prix : 3 @ 500", "a@b"],
)
def test_text_without_address_is_kept(text):
    assert redact_text(text) == text


def test_masking_stays_linear_on_hostile_text():
    text = "a." * 20_000 + "@" + "b." * 20_000
    assert len(redact_text(text)) <= len(text)
