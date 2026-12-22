"""Masquage des numéros quelle que soit leur écriture (BE-014-b, constat QA M1).

Numéros fictifs.
"""

import pytest

from apps.accounts.phone import normalize_phone
from apps.core.log_filters import PHONE_MASK, mask_free_text, redact_text

# Écritures citées par la QA, toutes acceptées par `normalize_phone`.
QA_LAYOUTS = [
    "622 123 456",
    "622-123-456",
    "622.123.456",
    "(622) 12 34 56",
    "6 22 12 34 56",
    "622  12  34  56",
    "62 21 23 456",
]
PREFIXED = ["+224 622 123 456", "00224 6 22 12 34 56", "(+224) 622  12  34  56"]
UNUSUAL_LAYOUTS = ["6221 23 456", "62 212 34 56", "6 2 2 1 2 3 4 5 6", "(62)(21)(23)456"]
HARMLESS = [
    "Appel du 2026-12-22 14:30:00",
    "Reçu le 22/12/2026 à 14 h 30",
    "2026-12-22T14:30:00.612345Z",
    "Paiement de 650 000 000 GNF",
    "Paiement de 650.000.000 FG",
    "Total : 1 650 000 000 GNF",
    "Montant 25 000 GNF, solde 1 200 000",
    "dossier 6123456789",
    "commande 1234567890",
    "uuid 0b6f3c1e-6123-4567-8901-2f7e5a4d9c11",
    "latitude 9.641185 longitude -13.578401",
    "version 6.12.3",
    "3 essais en 900 s, 20 par 3600 s",
]


@pytest.mark.parametrize("written", QA_LAYOUTS + PREFIXED + UNUSUAL_LAYOUTS)
def test_every_tested_layout_is_a_number_the_application_accepts(written):
    assert normalize_phone(written) == "+224622123456"


@pytest.mark.parametrize("written", QA_LAYOUTS + PREFIXED)
def test_logs_mask_the_layout(written):
    masked = redact_text(f"Rappelé au {written} ce matin")

    assert PHONE_MASK in masked
    assert not any(c.isdigit() for c in masked.replace("224", ""))


@pytest.mark.parametrize("written", QA_LAYOUTS + PREFIXED + UNUSUAL_LAYOUTS)
def test_free_text_masks_any_layout(written):
    masked = mask_free_text(f"Rappelé au {written} ce matin")

    assert PHONE_MASK in masked
    assert not any(c.isdigit() for c in masked.replace("224", ""))


@pytest.mark.parametrize("text", HARMLESS)
def test_dates_amounts_and_identifiers_are_left_untouched(text):
    assert redact_text(text) == text
    assert mask_free_text(text) == text


@pytest.mark.parametrize(
    "text",
    [
        "Deux numéros : 622 123 456 / 622 654 321",
        "622123456 622654321",
        "le 2 622 123 456",
        "rappel 22 6 22 12 34 56",
    ],
)
def test_free_text_masks_numbers_next_to_other_digits(text):
    masked = mask_free_text(text)

    assert "123" not in masked and "654" not in masked and "12 34" not in masked
