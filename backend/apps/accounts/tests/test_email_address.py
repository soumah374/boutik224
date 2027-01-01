"""BE-014-a : normalisation prudente et masquage d'une adresse e-mail."""

import pytest

from apps.accounts.email_address import (
    EmailAddressError,
    email_lookup_key,
    mask_email,
    normalize_email,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("awa@example.com", "awa@example.com"),
        ("  awa@example.com \n", "awa@example.com"),
        ("\u00a0awa@example.com\u2003", "awa@example.com"),
        # La partie locale est gardée telle que saisie : c'est là que le code part.
        ("Awa.Diallo@EXAMPLE.com", "Awa.Diallo@example.com"),
        ("awa+boutik@example.com", "awa+boutik@example.com"),
        ("o'awa@sub.example.org", "o'awa@sub.example.org"),
        ("awa@xn--exmple-cua.com", "awa@xn--exmple-cua.com"),
    ],
)
def test_address_is_normalized(raw, expected):
    assert normalize_email(raw) == expected


def test_points_and_suffixes_never_merge_two_boxes():
    keys = {
        email_lookup_key(value)
        for value in ("awadiallo@example.com", "awa.diallo@example.com", "awadiallo+1@example.com")
    }
    assert len(keys) == 3


def test_uniqueness_ignores_case_only():
    assert email_lookup_key("Awa@Example.com") == email_lookup_key("awa@example.com")


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "awa",
        "awa@",
        "@example.com",
        "awa@@example.com",
        "awa@localhost",
        "awa@example.com.",
        "awa@-example.com",
        "awa@exa_mple.com",
        "awa@127.0.0.1",
        ".awa@example.com",
        "awa.@example.com",
        "a..wa@example.com",
        "awa diallo@example.com",
        '"awa"@example.com',
        "Awa <awa@example.com>",
        "awa@example.com, tiers@example.com",
        "awa@example.com\r\nBcc: tiers@example.com",
        "awa\x00@example.com",
        # Unicode : refusé plutôt que rapproché d'une autre boîte.
        "awà@example.com",
        "awa@exàmple.com",
        "\uff41wa@example.com",
        "a" * 65 + "@example.com",
        "awa@" + ".".join(["b" * 60] * 5) + ".com",
    ],
)
def test_doubtful_address_is_refused(raw):
    with pytest.raises(EmailAddressError):
        normalize_email(raw)


@pytest.mark.parametrize("raw", [None, 12, ["awa@example.com"]])
def test_only_text_is_accepted(raw):
    with pytest.raises(EmailAddressError):
        normalize_email(raw)


def test_mask_keeps_neither_the_box_nor_the_domain_name():
    assert mask_email("mariama@example.com") == "m***@e***.com"


@pytest.mark.parametrize("raw", [None, ""])
def test_mask_of_nothing_is_none(raw):
    assert mask_email(raw) is None
