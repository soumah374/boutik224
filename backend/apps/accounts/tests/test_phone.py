import pytest
from django.core.exceptions import ValidationError

from apps.accounts.phone import PhoneNumberError, mask_phone, normalize_phone


@pytest.mark.parametrize(
    "raw",
    [
        "622 12 34 56",
        "622-12-34-56",
        "622.12.34.56",
        "622123456",
        "+224 622 12 34 56",
        "+224622123456",
        "00224622123456",
        "00 224 622 12 34 56",
        "224622123456",
        "  622 12 34 56  ",
        "(+224) 622 12 34 56",
    ],
)
def test_valid_guinean_mobile_numbers_are_normalized_to_e164(raw):
    assert normalize_phone(raw) == "+224622123456"


@pytest.mark.parametrize(
    "prefix", ["620", "621", "622", "623", "624", "625", "626", "628", "655", "664", "666"]
)
def test_usual_mobile_prefixes_are_accepted(prefix):
    assert normalize_phone(f"{prefix}123456") == f"+224{prefix}123456"


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "abc",
        "622 12 34",  # trop court
        "62212345",
        "6221234567",  # trop long
        "+224 622 12 34 567",
        "100000000",  # préfixe non attribué
        "+224 100 00 00 00",
        "622 12 34 5a",  # lettres
        "1-800-FLOWERS",
        "+221 77 123 45 67",  # Sénégal : hors périmètre
        "+33 6 12 34 56 78",  # France : hors périmètre
        "0033612345678",
        "+224 30 45 12 34",  # fixe : pas de SMS
        None,
    ],
)
def test_invalid_numbers_are_rejected_with_french_message(raw):
    with pytest.raises(PhoneNumberError) as exc:
        normalize_phone(raw)
    assert isinstance(exc.value, ValidationError)
    assert exc.value.code == "invalid_phone"
    assert "numéro" in exc.value.messages[0].lower()


def test_error_message_does_not_leak_the_number():
    with pytest.raises(PhoneNumberError) as exc:
        normalize_phone("+221771234567")
    assert "771234567" not in " ".join(exc.value.messages)


def test_mask_phone_keeps_only_the_last_two_digits():
    assert mask_phone("+224622123456") == "+224 ******56"
    assert "6221234" not in mask_phone("+224622123456")


def test_mask_phone_tolerates_empty_values():
    assert mask_phone("") == ""
    assert mask_phone(None) == ""
