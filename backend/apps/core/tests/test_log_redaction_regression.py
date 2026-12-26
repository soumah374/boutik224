"""Garde-fou du masquage : écritures citées en revue, chacune dans plusieurs contextes (BE-014-d).

Numéros fictifs.
"""

import random
import re
import time

import pytest

from apps.core.log_filters import (
    PHONE_MASK,
    mask_free_text,
    mask_phone_numbers,
    redact_text,
    redact_value,
)

# Masquées dans les logs et dans le motif.
TRIPLETS = [
    "622 123 456",
    "622-123-456",
    "622.123.456",
    "622  123  456",
    "+224 622 123 456",
]
OTHER_LOG_LAYOUTS = [
    "621234567",
    "622123456",
    "622 12 34 56",
    "(622) 12 34 56",
    "6 22 12 34 56",
    "622  12  34  56",
    "62 21 23 456",
    "00224 6 22 12 34 56",
    "(+224) 622  12  34  56",
    "+224622123456",
    "00224622123456",
    "224 622 12 34 56",
    "+224_622123456",
    "+224/622123456",
    "%2B224622123456",
    "%2B224%20622%2012%2034%2056",
    "%252B224622123456",
    "622%2012%2034%2056",
]
# Détectées seulement dans le motif (limite déclarée des logs).
FREE_TEXT_LAYOUTS = [
    "6221 23 456",
    "62 212 34 56",
    "6 2 2 1 2 3 4 5 6",
    "(62)(21)(23)456",
    "622,12,34,56",
    "622, 123, 456",
    "622\u201312\u201334\u201356",
    "622\u2014123\u2014456",
    "622\u00b712\u00b734\u00b756",
    "622*12*34*56",
    "622 ; 12 ; 34 ; 56",
]

# (avant, après) : le numéro est placé entre les deux.
CONTEXTS = {
    "seul": ("", ""),
    "dans une phrase": ("Rappelé au ", " ce matin"),
    "après une abréviation": ("Tél.", ""),
    "collé à un mot": ("au", ""),
    "après un souligné": ("A_", ""),
    "suivi de 200": ("", " 200"),
    "suivi de 503": ("", " 503"),
    "suivi de 000": ("", " 000"),
    "suivi de 100": ("", " 100"),
    "suivi d'un code HTTP": ("", " 200 OK"),
    "suivi de deux nombres": ("", " 200 300"),
    "suivi d'un point": ("", "."),
    "suivi d'une virgule": ("", ", puis"),
    "suivi d'un point-virgule": ("", ";"),
    "suivi de deux-points": ("", ": absent"),
    "entre parenthèses": ("(", ")"),
    "entre guillemets": ('"', '"'),
}
CURRENCIES = [" GNF", " FG", " francs"]


def _digits(text: str) -> str:
    return "".join(c for c in text.replace("00224", "").replace("224", "") if c.isdigit())


def _assert_hidden(mask, layout: str, before: str, after: str) -> None:
    masked = mask(f"{before}{layout}{after}")

    assert PHONE_MASK in masked, masked
    assert _digits(masked) == _digits(before + after), masked
    assert mask(masked) == masked


@pytest.mark.parametrize("context", CONTEXTS)
@pytest.mark.parametrize("layout", TRIPLETS + OTHER_LOG_LAYOUTS)
def test_logs_mask_every_reviewed_layout_in_context(layout, context):
    _assert_hidden(redact_text, layout, *CONTEXTS[context])


@pytest.mark.parametrize("context", CONTEXTS)
@pytest.mark.parametrize("layout", TRIPLETS + OTHER_LOG_LAYOUTS + FREE_TEXT_LAYOUTS)
def test_free_text_masks_every_reviewed_layout_in_context(layout, context):
    _assert_hidden(mask_free_text, layout, *CONTEXTS[context])


@pytest.mark.parametrize("currency", CURRENCIES)
@pytest.mark.parametrize("layout", ["622 12 34 56", "622123456", "6 22 12 34 56", "62 21 23 456"])
def test_only_three_digit_groups_followed_by_a_currency_are_an_amount(layout, currency):
    _assert_hidden(redact_text, layout, "", currency)
    _assert_hidden(mask_free_text, layout, "", currency)


@pytest.mark.parametrize("currency", CURRENCIES)
@pytest.mark.parametrize("layout", ["6221 23 456", "622,12,34,56", "62 212 34 56"])
def test_free_text_masks_an_unusual_layout_followed_by_a_currency(layout, currency):
    _assert_hidden(mask_free_text, layout, "Rappelé au ", currency)


@pytest.mark.parametrize("currency", CURRENCIES)
@pytest.mark.parametrize("amount", ["650 000 000", "650.000.000", "622 123 456"])
def test_an_amount_with_its_currency_stays_readable(amount, currency):
    text = f"total {amount}{currency}"

    assert redact_text(text) == text
    assert mask_free_text(text) == text


# Chiffres décimaux non ASCII, acceptés par `normalize_phone`.
_ZEROS = {"arabes": "\u0660", "persans": "\u06f0", "n'ko": "\u07c0", "pleine chasse": "\uff10"}


def _written_with(zero: str, text: str) -> str:
    return "".join(chr(ord(zero) + int(c)) if c in "0123456789" else c for c in text)


@pytest.mark.parametrize("script", _ZEROS)
@pytest.mark.parametrize(
    "layout",
    ["622123456", "622 12 34 56", "622 123 456", "+224 622 12 34 56", "00224622123456"],
)
@pytest.mark.parametrize("mask", [redact_text, mask_free_text], ids=["logs", "motif"])
def test_non_ascii_digits_are_masked_and_the_rest_is_untouched(mask, layout, script):
    other = _written_with(_ZEROS[script], "12")
    written = _written_with(_ZEROS[script], layout)

    masked = mask(f"Étage {other}, rappelé au {written} — merci")

    assert masked == f"Étage {other}, rappelé au {PHONE_MASK} — merci"


def test_numbers_placed_before_a_phone_do_not_leave_part_of_it():
    # « 62 622 12 34 » forme aussi neuf chiffres : le numéro qui suit doit être masqué en entier.
    masked = mask_free_text("lot 62 622,12,34,56 fin")

    assert masked == f"lot {PHONE_MASK} fin"


def test_numbers_placed_before_a_phone_do_not_leave_part_of_it_in_a_published_text():
    assert mask_phone_numbers("lot 62 622 12 34 56 fin") == f"lot {PHONE_MASK} fin"


@pytest.mark.parametrize("text", ["Prix 622 123 456", "600 000 000 GNF", "600 x 600 x 600 mm"])
def test_prices_and_sizes_stay_readable_in_a_published_text(text):
    assert mask_phone_numbers(text) == text


@pytest.mark.parametrize("length", [32, 40, 64])
def test_a_number_inside_a_hash_of_a_usual_size_stays_readable(length):
    text = "sha " + "a" * (length - 10) + "f621234567"

    assert redact_text(text) == text


@pytest.mark.parametrize("glued", ["622123456abcdefabcd", "abcdefabcd622123456"])
def test_a_number_glued_to_hexadecimal_letters_of_another_size_is_not_taken_for_a_hash(glued):
    # Ni UUID ni taille d'empreinte : le numéro n'est pas protégé par l'exception technique.
    masked = redact_text(f"ref {glued}")

    assert "622123456" not in masked, masked


# Coût : une entrée 8 fois plus longue prend environ 8 fois plus de temps (64 si quadratique).
def _cost(run, text: str) -> float:
    timings = []
    for _ in range(3):
        started = time.process_time()
        run(text)
        timings.append(time.process_time() - started)
    return min(timings)


def _repeated(unit: str, length: int) -> str:
    return (unit * (length // len(unit) + 1))[:length]


@pytest.mark.parametrize(
    ("unit", "length"),
    [
        ("token-", 500),
        ("a-", 2_000),
        ("a_", 2_000),
        ("otp_", 2_000),
        ("eyJ-", 4_000),
        ("a.", 4_000),
    ],
)
def test_cost_stays_linear_on_long_chains(unit, length):
    small = _cost(redact_text, _repeated(unit, length))
    large = _cost(redact_text, _repeated(unit, length * 8))

    assert large < max(small, 0.002) * 24


def test_cost_stays_linear_on_a_long_field_name():
    def run(key: str) -> None:
        redact_value({key: 1})

    small = _cost(run, _repeated("otp_", 2_000) + "!")
    large = _cost(run, _repeated("otp_", 16_000) + "!")

    assert large < max(small, 0.002) * 24


@pytest.mark.parametrize(
    "text",
    [
        "x-token=s3cr3t",
        "a--api_key: s3cr3t",
        "api-key=s3cr3t",
        "a=token=s3cr3t",
        "HTTP_AUTHORIZATION=Bearer s3cr3t",
        "?otp_code=s3cr3t&page=2",
    ],
)
def test_secrets_are_still_masked_whatever_precedes_the_key(text):
    assert "s3cr3t" not in redact_text(text)


@pytest.mark.parametrize("text", ["mytoken=abc", "tokens=3", "secretariat: ouvert"])
def test_a_word_that_only_contains_a_keyword_is_left_alone(text):
    assert redact_text(text) == text


# Revue BE-014-d : des chiffres avant le numéro, un prix après.
NUMBERS_BEFORE = ["600 000", "650 000", "503", "HTTP 200", "62", "1 600 000", "65 43 21"]
SEPARATORS = [" ", " - ", ".", " / ", "\n"]


@pytest.mark.parametrize("separator", SEPARATORS)
@pytest.mark.parametrize("before", NUMBERS_BEFORE)
@pytest.mark.parametrize("layout", ["622 123 456", "622 12 34 56", "622-123-456"])
@pytest.mark.parametrize("mask", [redact_text, mask_free_text], ids=["logs", "motif"])
def test_digits_before_a_number_never_leave_part_of_it(mask, layout, before, separator):
    masked = mask(f"total {before}{separator}{layout}")

    assert masked.endswith(PHONE_MASK), masked
    assert mask(masked) == masked


def test_a_number_after_an_amount_and_a_comma_is_masked_in_free_text():
    masked = mask_free_text("600 000, 600 000 622 123 456")

    assert masked.endswith(PHONE_MASK), masked


PRICES = [
    "25 000 GNF",
    "150 000 GNF",
    "1 500 000 FG",
    "650 000 000 GNF",
    "650.000.000 francs",
    "500 GNF",
]


@pytest.mark.parametrize("separator", [", ", " - ", ". ", "\n"])
@pytest.mark.parametrize("price", PRICES)
@pytest.mark.parametrize(
    "layout",
    ["622 61 23 45", "622 65 43 21", "664 61 62 63", "622 612 345", "+224 622 61 23 45"],
)
def test_a_price_after_a_published_number_stays_whole(layout, price, separator):
    text = f"Appelez le {layout}{separator}{price}"

    assert mask_phone_numbers(text) == f"Appelez le {PHONE_MASK}{separator}{price}"


@pytest.mark.parametrize(
    "mask", [redact_text, mask_free_text, mask_phone_numbers], ids=["logs", "motif", "publié"]
)
@pytest.mark.parametrize("layout", ["622 12 34 56", "622 123 456", "62 21 23 456"])
@pytest.mark.parametrize("after", [" 200 OK", " 150 000 F", " 25 000 GNF"])
def test_what_follows_a_number_stays_readable_when_only_one_reading_exists(mask, layout, after):
    assert mask(f"appel {layout}{after}") == f"appel {PHONE_MASK}{after}"


# Décision du 2026-12-25 : en cas de doute, on masque, même si le nombre voisin est entamé.
@pytest.mark.parametrize(
    "mask", [redact_text, mask_free_text, mask_phone_numbers], ids=["logs", "motif", "publié"]
)
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("appel 622 61 23 45 200 OK", f"appel {PHONE_MASK} OK"),
        ("appel 622 612 345 150 000 F", f"appel {PHONE_MASK} 000 F"),
        ("appel 622-612-345 150 000 F", f"appel {PHONE_MASK} 000 F"),
    ],
)
def test_when_in_doubt_the_neighbouring_number_is_masked_too(mask, text, expected):
    assert mask(text) == expected


@pytest.mark.parametrize("before", ["Prix 600 000", "Tarif : 650 000"])
def test_a_price_without_currency_does_not_hide_the_number_that_follows(before):
    masked = mask_phone_numbers(f"{before} 622 12 34 56")

    assert masked == f"{before} {PHONE_MASK}"


def test_two_published_numbers_side_by_side_are_both_masked():
    masked = mask_phone_numbers("622 61 23 45 664 61 23 45")

    assert not re.search(r"\d", masked), masked


def test_several_overlapping_readings_are_masked_to_the_last_one():
    # 62 61 62 212 → 61 62 212 34 → 62 212 34 56 : trois lectures qui se chevauchent.
    assert mask_phone_numbers("lot 62 61 62 212 34 56 fin") == f"lot {PHONE_MASK} fin"


def test_an_unusual_layout_in_another_script_is_masked_in_free_text():
    written = _written_with(_ZEROS["arabes"], "6221,23,456")

    assert mask_free_text(f"vu {written} hier") == f"vu {PHONE_MASK} hier"


def test_what_precedes_a_glued_jwt_is_kept():
    masked = redact_text("session-eyJhbGciOi.eyJzdWIiOi.c2lnbmF0dXJl fin")

    assert masked == "session-[REDACTED] fin"


@pytest.mark.parametrize("length", [56, 96, 128])
def test_a_number_inside_a_longer_hash_stays_readable(length):
    text = "sha " + "a" * (length - 10) + "f621234567"

    assert redact_text(text) == text


@pytest.mark.parametrize("unit", ["prix ", "GNF 622 12 34 56 ", "600 000 ", "622123456 "])
@pytest.mark.parametrize(
    "mask", [redact_text, mask_free_text, mask_phone_numbers], ids=["logs", "motif", "publié"]
)
def test_cost_stays_linear_on_repeated_numbers_and_prices(mask, unit):
    small = _cost(mask, _repeated(unit, 2_000))
    large = _cost(mask, _repeated(unit, 16_000))

    assert large < max(small, 0.002) * 24


# Contre-revue BE-014-d.
@pytest.mark.parametrize(
    ("layout", "after"),
    [
        ("622 612 345", ", 150 000"),
        ("622 612 345", ", 150 000 F"),
        ("622 612 345", " - 250 000 la paire"),
        ("622 612 345", "\n150,000 GNF"),
        ("622.123.664", " - 250 000 la paire"),
    ],
)
def test_a_number_ends_where_its_separator_changes(layout, after):
    assert mask_phone_numbers(f"Appelez le {layout}{after}") == f"Appelez le {PHONE_MASK}{after}"


def test_a_usual_layout_read_across_two_numbers_does_not_hide_the_second():
    # « 607 66 89 00 » a la forme habituelle, mais chevauche les deux vrais numéros.
    assert redact_text("620.013.607 66 89 00 831") == PHONE_MASK


def test_two_numbers_then_an_amount_are_not_read_as_one_long_amount():
    masked = mask_phone_numbers("650 620 488 668 773 321 650 000 000 GNF")

    assert masked == f"{PHONE_MASK} 650 000 000 GNF"


@pytest.mark.parametrize("before", ["", "lot 62 - ", "total 613 718 - ", "ref 65 43 21 / "])
@pytest.mark.parametrize("layout", ["657 800 633", "650-68-72-73", "658 66 65 75", "625.622.202"])
@pytest.mark.parametrize("after", [", 150 000 F", " / 150 000", ". 150,000 GNF"])
def test_the_number_is_hidden_and_what_follows_kept_whatever_precedes(before, layout, after):
    masked = mask_phone_numbers(f"{before}{layout}{after}")

    assert masked.endswith(f"{PHONE_MASK}{after}"), masked


@pytest.mark.parametrize(
    "mask", [redact_text, mask_free_text, mask_phone_numbers], ids=["logs", "motif", "publié"]
)
@pytest.mark.parametrize(
    "text",
    ["HTTP 200, 669 621 942 666-80-80-64", "621 662 421 660-24-25-40", "607 162 656-30-86-29"],
)
def test_a_change_of_separator_inside_a_second_number_is_not_an_end(mask, text):
    masked = mask(text)

    assert masked.endswith(PHONE_MASK), masked


# Troisième revue BE-014-d : aucun chiffre d'un numéro ne reste, quoi qu'il y ait autour.
LAYOUTS = [(3, 2, 2, 2), (3, 3, 3), (2, 2, 2, 3), (1, 2, 2, 2, 2)]
BEFORE = ["", "62", "613 012", "65 43 21", "HTTP 200", "25 000", "1 600 000"]


def _written_as(layout, separators, digits, rng):
    pieces, begin = [], 0
    for size in layout:
        pieces.append(digits[begin : begin + size])
        begin += size
    text = pieces[0]
    for piece in pieces[1:]:
        text += rng.choice(separators) + piece
    return text


@pytest.mark.parametrize(
    "mask", [redact_text, mask_free_text, mask_phone_numbers], ids=["logs", "motif", "publié"]
)
@pytest.mark.parametrize(
    "separators", [" ", ".", "-", " .-"], ids=["espace", "point", "tiret", "mêlés"]
)
def test_no_digit_of_two_neighbouring_numbers_is_ever_left(mask, separators):
    rng = random.Random(2026)  # noqa: S311
    left = []
    for _ in range(1_500):
        # Des lettres à la place des chiffres gardés : seuls les numéros comptent.
        numbers = ["6" + "".join(rng.choices("0126", k=8)) for _ in range(2)]
        first, second = (
            _written_as(rng.choice(LAYOUTS), separators, number, rng) for number in numbers
        )
        between = rng.choice([" ", ", ", " / ", "\n", " - ", " et "])
        text = f"vu {first}{between}{second} fin"
        if re.search(r"\d", masked := mask(text)):
            left.append((text, masked))

    assert left == []


@pytest.mark.parametrize(
    "mask", [redact_text, mask_free_text, mask_phone_numbers], ids=["logs", "motif", "publié"]
)
@pytest.mark.parametrize(
    "separators", [" ", ".", "-", " .-"], ids=["espace", "point", "tiret", "mêlés"]
)
def test_no_digit_of_a_number_is_left_whatever_surrounds_it(mask, separators):
    rng = random.Random(224)  # noqa: S311
    left = []
    for _ in range(1_500):
        # Les chiffres 7, 8 et 9 ne servent qu'au numéro.
        number = "6" + "".join(rng.choices("6789", k=8))
        written = _written_as(rng.choice(LAYOUTS), separators, number, rng)
        before, after = rng.choice(BEFORE), rng.choice(["", "150 000 F", "200 OK"])
        glue = rng.choice([" ", ", ", " / ", "\n", " - "])
        text = f"vu {before}{glue if before else ''}{written}{glue if after else ''}{after}"
        if re.search(r"[789]", masked := mask(text)):
            left.append((text, masked))

    assert left == []


@pytest.mark.parametrize(
    "text",
    [
        "62 61 41 638, 66 35 58 697",
        "626 341 685 / 66 78 31 012",
        "62 62 11 675 / 62 21 23 456",
        "620.013.607 66 89 00 831",
        "62-98-11-675 / 69-04-16-802",
        "617 717.622 65 74 06.310",
    ],
)
@pytest.mark.parametrize(
    "mask", [redact_text, mask_free_text, mask_phone_numbers], ids=["logs", "motif", "publié"]
)
def test_the_reviewed_pairs_of_numbers_are_masked_whole(mask, text):
    assert not re.search(r"\d", mask(f"Appelez le {text}"))


@pytest.mark.parametrize(
    "mask", [redact_text, mask_free_text, mask_phone_numbers], ids=["logs", "motif", "publié"]
)
def test_a_number_with_its_country_code_is_never_in_doubt(mask):
    text = "appel +224 622 63 15 06 150 000 F"

    assert mask(text) == f"appel {PHONE_MASK} 150 000 F"


# Quatrième revue BE-014-d.
ALL_MASKS = pytest.mark.parametrize(
    "mask", [redact_text, mask_free_text, mask_phone_numbers], ids=["logs", "motif", "publié"]
)


@ALL_MASKS
@pytest.mark.parametrize("before", ["GET /search?q=", "phone=", "vu "])
def test_a_number_written_with_plus_signs_is_masked(mask, before):
    # Une espace devient « + » dans l'adresse d'une recherche.
    assert mask(f"{before}622+12+34+56 fin") == f"{before}{PHONE_MASK} fin"


@pytest.mark.parametrize("layout", ["622  612 345", "(622) 612 345", "622\u00a0612 345"])
def test_blanks_and_parentheses_do_not_make_a_number_doubtful(layout):
    assert mask_phone_numbers(f"appel {layout}, 150 000") == f"appel {PHONE_MASK}, 150 000"


def test_a_price_followed_by_another_stays_readable_in_a_published_text():
    text = "Prix : 622 650 620, 150 000 la paire"

    assert mask_phone_numbers(text) == text


@pytest.mark.parametrize("number", ["622 12 34 56", "622 612 345", "622-123-456"])
def test_a_number_that_starts_inside_what_looked_like_a_price_is_masked(number):
    assert mask_phone_numbers(f"Prix 600 000 {number}") == f"Prix 600 000 {PHONE_MASK}"


@ALL_MASKS
def test_the_country_code_without_plus_is_hidden_with_the_number(mask):
    assert mask("vu 224 622 12 34 56 fin") == f"vu {PHONE_MASK} fin"


@ALL_MASKS
@pytest.mark.parametrize("number", ["622-00 49+66", "622_32-27 60", "622+32_27.60"])
def test_simple_separators_may_be_mixed_after_another_number(mask, number):
    masked = mask(f"total 613 012 {number} fin")

    assert masked.endswith(f"{PHONE_MASK} fin"), masked


# Cinquième revue BE-014-d.
@pytest.mark.parametrize(
    ("text", "digits"),
    [
        ("Prix 600 000 650 000 622 000 123", "123"),
        ("Tarif : 650 000 - 600 000 - 664 000 000", "664"),
        ("Prix 600 000 622, 12 34 56", "34"),
        ("Stand 650 000 622 - 12 34 56", "34"),
        ("Stand 650 000 622 / 12-34 56", "34"),
        ("Stand 650 000 622, 612 789 fin", "789"),
    ],
)
@ALL_MASKS
def test_prices_before_a_number_do_not_publish_it(mask, text, digits):
    if mask is redact_text and "," in text:
        pytest.skip("la virgule n'est pas un séparateur dans les logs (limite déclarée)")

    assert digits not in mask(text)


@pytest.mark.parametrize(
    ("mask", "separators"),
    [
        (redact_text, [" ", ".", "-", "_", "/", "  ", " - ", " / "]),
        (mask_free_text, [" ", ".", "-", "_", "/", "+", ", ", " - ", " / ", " – ", "\n", " : "]),
    ],
    ids=["logs", "motif"],
)
def test_private_texts_never_keep_a_digit_of_a_number_however_it_is_written(mask, separators):
    rng = random.Random(5)  # noqa: S311
    left = []
    for _ in range(3_000):
        number = "6" + "".join(rng.choices("6789", k=8))
        written = _written_as(rng.choice(LAYOUTS), separators, number, rng)
        before = rng.choice([*BEFORE, "650 000", "602 012", "600 000 650 000"])
        after = rng.choice(["", " 150 000 F", ", 150 000 GNF"])
        text = f"vu {before} {written}{after}"
        if re.search(r"[789]", masked := mask(text)):
            left.append((text, masked))

    assert left == []


@pytest.mark.parametrize("layout", ["622/612/345", "622 / 612 / 345"])
def test_any_separator_used_throughout_a_number_keeps_the_amount_that_follows(layout):
    assert mask_phone_numbers(f"appel {layout}, 150 000 F") == f"appel {PHONE_MASK}, 150 000 F"
