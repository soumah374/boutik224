"""BE-015-a (m2, m3) : la légende masque les numéros seulement, sans caractères invisibles."""

import pytest

from .factories import ShopFactory
from .test_realizations import add

pytestmark = pytest.mark.django_db


def stored(caption: str) -> str:
    response = add(ShopFactory(), caption=caption)
    assert response.status_code == 201, response.content
    return response.json()["caption"]


@pytest.mark.parametrize(
    "caption",
    [
        "Portail 600×200×300 mm",
        "Portail 600 * 200 * 300",
        "Poutre 600-200-300 mm",
        "Sac de 600 200 300 kg",
        "GNF 650 000 000",
        "650 000 000 FCFA",
        "650000000 GNF",
        "Prix 650000000",
        "Prix : 650 000 000",
        "Tarif 650.000.000",
        "650 000 000 francs",
        "Secret: bois d'ébène",
        "Cookie: maison",
        "Bearer of light",
        "Surface 12 m², ½ tarif, n° 3",
    ],
)
def test_dimensions_prices_and_ordinary_words_are_left_untouched(caption):
    assert stored(caption) == caption


@pytest.mark.parametrize(
    "number",
    [
        "622123456",
        "622 12 34 56",
        "622-123-456",
        "+224 622 123 456",
        "00224622123456",
        "6 22 12 34 56",
        "622,123,456",
        "Tél.622123456",
        "622x12x34x56 ou 622 123 456",
        "622 12 34 56 GNF",
        "622 12 34 56 mm",
        "Prix 622 12 34 56",
        "+224 622 123 456 GNF",
        "622 123 456 m'appeler",
    ],
)
def test_phone_numbers_are_still_masked(number):
    result = stored(f"Appelez {number}")
    assert "[PHONE]" in result, result
    assert "12 34 56" not in result and "123456" not in result and "123 456" not in result


@pytest.mark.parametrize("char", ["\u202e", "\u200b", "\u2066", "\ufeff", "\u00ad", "\u3164"])
def test_invisible_and_direction_characters_are_removed(char):
    assert stored(f"Porte {char} en{char}bois") == "Porte enbois"


def test_an_emoji_sequence_keeps_its_joiner():
    family = "\U0001f469\u200d\U0001f469\u200d\U0001f467"
    assert stored(f"Atelier {family}") == f"Atelier {family}"


@pytest.mark.parametrize(
    "number",
    [
        "６２２１２３４５６",  # pleine chasse
        "٦٢٢١٢٣٤٥٦",  # chiffres arabes orientaux
        "622\u200b123\u200b456",
        "６２２ １２ ３４ ５６",
    ],
)
def test_numbers_written_with_other_digits_or_hidden_characters_are_masked(number):
    assert stored(f"Appelez {number}") == "Appelez [PHONE]"


def test_an_invisible_only_caption_is_stored_empty():
    assert stored("\u200b\u202e") == ""


ADLAM_ZERO, NKO_ZERO = 0x1E950, 0x07C0
GUINEAN_SCRIPTS = pytest.mark.parametrize("zero", [ADLAM_ZERO, NKO_ZERO], ids=["adlam", "nko"])


def written_in(zero: int, text: str) -> str:
    return "".join(chr(zero + int(c)) if c.isdigit() else c for c in text)


@GUINEAN_SCRIPTS
@pytest.mark.parametrize(
    "text", ["Porte 12", "Depuis 2019", "GNF 650 000 000", "Cotes 600×200×300", "Lot 45 et 67"]
)
def test_guinean_digits_are_stored_as_written(zero, text):
    """Pular (adlam) et maninka (n'ko) : la légende n'est pas transcrite."""
    caption = written_in(zero, text)
    assert stored(caption) == caption


@GUINEAN_SCRIPTS
@pytest.mark.parametrize("number", ["622123456", "622 12 34 56", "+224 622 123 456"])
def test_numbers_written_with_guinean_digits_are_still_masked(zero, number):
    caption = f"Porte {written_in(zero, '12')}, appelez {written_in(zero, number)}"
    assert stored(caption) == f"Porte {written_in(zero, '12')}, appelez [PHONE]"
