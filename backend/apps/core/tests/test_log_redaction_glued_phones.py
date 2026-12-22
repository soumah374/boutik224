"""Numéros collés à un point ou à une lettre, et lisibilité des logs (BE-014-c).

Numéros fictifs.
"""

import time

import pytest

from apps.core.log_filters import PHONE_MASK, mask_free_text, redact_text

GLUED = [
    "Tél.622 12 34 56",
    "Tél.622123456",
    "M.622 123 456",
    "au622 123 456",
    "x622123456",
    "A_622123456",
    "Tel.(622) 12 34 56",
    "num.6 22 12 34 56",
    "au00224622123456",
    "au+224622123456",
    "au224 622 12 34 56",
    "de622123456",
]
# Saisies que l'application refuse comme numéro, mais qui en montrent un : masquées dans le motif.
FREE_TEXT_ONLY = [
    "622,12,34,56",
    "622, 123, 456",
    "622\u201312\u201334\u201356",
    "622\u2014123\u2014456",
    "622\u00b712\u00b734\u00b756",
    "622*12*34*56",
    "622 ; 12 ; 34 ; 56",
    "Tél622123456svp",
    "622123456bis",
    "622 12 34 56 GNF",
    "n\u00b0622123456",
]
READABLE = [
    "id 0b6f3c1e-8a52-4d0a-9c1b-a621234567cd",
    "id 0b6f3c1e-8a52-4d0a-9c1b-abc621234567",
    "id 12345678-1234-4123-8123-621234567890",
    "sha 9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a621234567",
    "etag 3f2b8a9c1d4e5f60718293a621234567",
    "cursor=abc621234567def",
    "peer 62.12.34.100:8080",
    "peer 10.6.12.34:5678",
    "durée 0.621234567 s",
    "2026-12-22T12:00:00.612345678Z",
    "le 22/12/2026 à 14:30:00",
    "total 650 000 000 GNF",
    "x650 000 000 GNF",
    "commande 1234567890, lot 612 345",
    "tailles 612 345 678 901",
]


def _digits_left(masked: str) -> str:
    return "".join(c for c in masked.replace("224", "") if c.isdigit())


@pytest.mark.parametrize("text", GLUED)
@pytest.mark.parametrize("mask", [redact_text, mask_free_text], ids=["logs", "motif"])
def test_a_number_glued_to_a_dot_or_a_letter_is_masked(mask, text):
    masked = mask(f"Rappelé {text} ce matin")

    assert PHONE_MASK in masked
    assert _digits_left(masked) == ""
    assert mask(masked) == masked


@pytest.mark.parametrize("text", FREE_TEXT_ONLY)
def test_free_text_favours_privacy(text):
    masked = mask_free_text(f"Rappelé {text} ce matin")

    assert PHONE_MASK in masked
    assert _digits_left(masked) == ""


@pytest.mark.parametrize("text", READABLE)
def test_logs_stay_readable(text):
    assert redact_text(text) == text


@pytest.mark.parametrize(
    "unit",
    ["1 ", "x622123456 ", "622 123 456 ", "a", "(", "6,", "0123456789abcdef", "62.12.34.100:1 "],
)
@pytest.mark.parametrize("mask", [redact_text, mask_free_text], ids=["logs", "motif"])
def test_cost_stays_linear_on_long_input(mask, unit):
    def cost(length: int) -> float:
        text = (unit * (length // len(unit) + 1))[:length]
        timings = []
        for _ in range(3):
            started = time.process_time()
            mask(text)
            timings.append(time.process_time() - started)
        return min(timings)

    small, large = cost(20_000), cost(160_000)

    # Entrée 8 fois plus longue : environ 8 fois plus de temps si linéaire, 64 si quadratique.
    assert large < max(small, 0.005) * 24
