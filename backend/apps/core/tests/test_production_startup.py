"""BE-001-a : démarrage sûr en production (clés, proxy, DEBUG, .env.example)."""

import importlib
import re
import sys
from pathlib import Path

import pytest
from django.core.exceptions import ImproperlyConfigured

from apps.core.tests.prod_env import BACKEND_DIR, PROD_ENV, PROD_SECRETS, boot_prod, import_prod

SECRET_NAMES = list(PROD_SECRETS)
SETTINGS_DIR = BACKEND_DIR / "config" / "settings"


# ------------------------------------------------------------------ nominal


def test_prod_loads_with_valid_keys_and_explicit_proxy_count(monkeypatch):
    prod = import_prod(monkeypatch)
    assert prod.DEBUG is False
    assert prod.TRUSTED_PROXY_COUNT == 1


def test_prod_accepts_an_explicit_zero_proxy_count(monkeypatch):
    assert import_prod(monkeypatch, TRUSTED_PROXY_COUNT="0").TRUSTED_PROXY_COUNT == 0


# ------------------------------------------------------------------ DEBUG


@pytest.mark.parametrize("name", ["DEBUG", "DJANGO_DEBUG"])
@pytest.mark.parametrize("value", ["1", "true", "True"])
def test_debug_is_false_in_prod_whatever_the_environment(monkeypatch, name, value):
    prod = import_prod(monkeypatch, **{name: value})
    assert prod.DEBUG is False


def test_real_startup_with_prod_settings_has_debug_false():
    result = boot_prod()
    assert result.returncode == 0, result.stderr[-1500:]
    assert result.stdout.strip() == "False"


# ------------------------------------------------------------------ clés : absence, longueur


@pytest.mark.parametrize("name", SECRET_NAMES)
def test_prod_refuses_a_missing_secret(monkeypatch, name):
    with pytest.raises(ImproperlyConfigured):
        import_prod(monkeypatch, **{name: None})


@pytest.mark.parametrize(
    "name", ["DJANGO_SECRET_KEY", "BLIND_INDEX_KEY", "OTP_HASH_KEY", "JWT_SIGNING_KEY"]
)
def test_prod_refuses_a_short_secret(monkeypatch, name):
    with pytest.raises(ImproperlyConfigured, match=name):
        import_prod(monkeypatch, **{name: "aZ3-kQ9xW"})


def test_prod_refuses_a_short_django_secret_key_below_50_characters(monkeypatch):
    with pytest.raises(ImproperlyConfigured, match="DJANGO_SECRET_KEY"):
        import_prod(monkeypatch, DJANGO_SECRET_KEY="aZ3-kQ9xW" * 4)


def test_prod_refuses_a_low_entropy_secret(monkeypatch):
    with pytest.raises(ImproperlyConfigured, match="OTP_HASH_KEY"):
        import_prod(monkeypatch, OTP_HASH_KEY="ab" * 24)


# ------------------------------------------------------------------ clés : distinctes entre elles


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("DJANGO_SECRET_KEY", "JWT_SIGNING_KEY"),
        ("BLIND_INDEX_KEY", "OTP_HASH_KEY"),
        ("OTP_HASH_KEY", "SHOP_QR_SIGNING_KEY"),
        ("JWT_SIGNING_KEY", "BLIND_INDEX_KEY"),
        ("DJANGO_SECRET_KEY", "SHOP_QR_SIGNING_KEY"),
    ],
)
def test_prod_refuses_two_identical_secrets(monkeypatch, first, second):
    with pytest.raises(ImproperlyConfigured, match=rf"{first}.*{second}|{second}.*{first}"):
        import_prod(monkeypatch, **{second: PROD_SECRETS[first]})


def test_prod_refuses_a_hmac_key_equal_to_an_encryption_key(monkeypatch):
    first_fernet = PROD_SECRETS["FIELD_ENCRYPTION_KEYS"].split(",")[0]
    with pytest.raises(ImproperlyConfigured, match="FIELD_ENCRYPTION_KEYS"):
        import_prod(monkeypatch, BLIND_INDEX_KEY=first_fernet)


def test_prod_refuses_duplicated_encryption_keys(monkeypatch):
    first_fernet = PROD_SECRETS["FIELD_ENCRYPTION_KEYS"].split(",")[0]
    with pytest.raises(ImproperlyConfigured, match="FIELD_ENCRYPTION_KEYS"):
        import_prod(monkeypatch, FIELD_ENCRYPTION_KEYS=f"{first_fernet},{first_fernet}")


# ------------------------------------------------------------------ clés : valeurs de dev / de test


def _published_keys() -> dict[str, str]:
    """Clés publiées dans le dépôt : valeurs par défaut de compose.yaml et clés de test.py."""
    keys: dict[str, str] = {}
    compose = (BACKEND_DIR / "compose.yaml").read_text()
    for name, value in re.findall(r"^\s+(\w*(?:KEY|KEYS))\s*:\s*\$\{\w+:-([^}]+)\}", compose, re.M):
        keys[f"compose:{name}"] = value
    test_settings = (SETTINGS_DIR / "test.py").read_text()
    for name, value in re.findall(
        r'os\.environ\.setdefault\(\s*"(\w*KEYS?)"\s*,\s*"([^"]+)"', test_settings
    ):
        keys[f"test:{name}"] = value
    return keys


def test_the_published_keys_are_found():
    # Garde-fou du garde-fou : si le format de compose.yaml / test.py change, ce test échoue.
    assert len(_published_keys()) >= 10


@pytest.mark.parametrize("published", sorted(_published_keys().items()))
@pytest.mark.parametrize("target", ["BLIND_INDEX_KEY", "OTP_HASH_KEY", "JWT_SIGNING_KEY"])
def test_prod_refuses_every_key_published_in_the_repository(monkeypatch, published, target):
    _, value = published
    if "," in value:
        value = value.split(",")[0]
    with pytest.raises(ImproperlyConfigured):
        import_prod(monkeypatch, **{target: value})


@pytest.mark.parametrize(
    "value",
    [
        "dev-only-insecure-otp-hash-key-00000000",
        "my-test-only-key-9f3k2j5h6g7d8s1a0q4w",
        "change-me-change-me-change-me-12345678",
        "INSECURE-" + "Qw3rTy9uIoP5aSdFgH7jKl1",
    ],
)
def test_prod_refuses_development_and_placeholder_markers(monkeypatch, value):
    with pytest.raises(ImproperlyConfigured, match="JWT_SIGNING_KEY"):
        import_prod(monkeypatch, JWT_SIGNING_KEY=value)


def test_prod_refuses_a_published_encryption_key_in_the_list(monkeypatch):
    dev_fernet = next(
        v for k, v in _published_keys().items() if k == "compose:FIELD_ENCRYPTION_KEYS"
    )
    keys = PROD_SECRETS["FIELD_ENCRYPTION_KEYS"] + "," + dev_fernet
    with pytest.raises(ImproperlyConfigured, match="FIELD_ENCRYPTION_KEYS"):
        import_prod(monkeypatch, FIELD_ENCRYPTION_KEYS=keys)


def test_prod_refuses_the_django_secret_key_of_the_test_environment(monkeypatch):
    with pytest.raises(ImproperlyConfigured, match="DJANGO_SECRET_KEY"):
        import_prod(monkeypatch, DJANGO_SECRET_KEY="test-only-secret-key-not-for-production")


def test_error_messages_never_contain_the_secret_value(monkeypatch):
    bad = "dev-only-insecure-jwt-signing-key-0000000"
    with pytest.raises(ImproperlyConfigured) as caught:
        import_prod(monkeypatch, JWT_SIGNING_KEY=bad)
    assert bad not in str(caught.value)
    with pytest.raises(ImproperlyConfigured) as caught:
        import_prod(monkeypatch, OTP_HASH_KEY=PROD_SECRETS["JWT_SIGNING_KEY"])
    assert PROD_SECRETS["JWT_SIGNING_KEY"] not in str(caught.value)


def test_real_startup_refuses_development_keys():
    result = boot_prod(BLIND_INDEX_KEY="dev-only-insecure-blind-index-key-000")
    assert result.returncode != 0
    assert "BLIND_INDEX_KEY" in result.stderr
    assert "dev-only-insecure-blind-index-key-000" not in result.stderr


# ------------------------------------------------------------------ proxy


def test_prod_requires_an_explicit_trusted_proxy_count(monkeypatch):
    with pytest.raises(ImproperlyConfigured, match="TRUSTED_PROXY_COUNT"):
        import_prod(monkeypatch, TRUSTED_PROXY_COUNT=None)


@pytest.mark.parametrize("value", ["", "  ", "-1", "abc", "1.5", "6", "100"])
def test_prod_refuses_an_invalid_trusted_proxy_count(monkeypatch, value):
    with pytest.raises(ImproperlyConfigured, match="TRUSTED_PROXY_COUNT"):
        import_prod(monkeypatch, TRUSTED_PROXY_COUNT=value)


@pytest.mark.parametrize("value", ["0", "1", "2", "5"])
def test_prod_accepts_a_reasonable_trusted_proxy_count(monkeypatch, value):
    assert int(value) == import_prod(monkeypatch, TRUSTED_PROXY_COUNT=value).TRUSTED_PROXY_COUNT


@pytest.mark.parametrize("hosts", ["*", "api.boutik224.example,*", ".boutik224.example,*"])
def test_prod_refuses_wildcard_allowed_hosts(monkeypatch, hosts):
    with pytest.raises(ImproperlyConfigured, match="DJANGO_ALLOWED_HOSTS"):
        import_prod(monkeypatch, DJANGO_ALLOWED_HOSTS=hosts)


def test_real_startup_requires_the_proxy_count():
    result = boot_prod(TRUSTED_PROXY_COUNT=None)
    assert result.returncode != 0
    assert "TRUSTED_PROXY_COUNT" in result.stderr


# ------------------------------------------------------------------ .env.example

ENV_EXAMPLE = BACKEND_DIR / ".env.example"
_ENV_CALL = re.compile(r"\benv(?:\.\w+)?\(\s*\"([A-Z][A-Z0-9_]+)\"")
_SMS_ADAPTER_VARS = [
    f"SMS_{alias}_{suffix}"
    for alias in ("AGGREGATOR", "OPERATOR")
    for suffix in ("BASE_URL", "API_KEY", "SENDER_ID")
]


def _variables_read_by_settings() -> set[str]:
    names: set[str] = set()
    for module in ("base.py", "prod.py"):
        names |= set(_ENV_CALL.findall((SETTINGS_DIR / module).read_text()))
    return names | set(_SMS_ADAPTER_VARS)


def _documented_variables() -> dict[str, str]:
    """Nom -> valeur pour chaque variable citée dans .env.example (active ou commentée)."""
    documented: dict[str, str] = {}
    for line in ENV_EXAMPLE.read_text().splitlines():
        for name, value in re.findall(r"(?<![A-Za-z0-9_])([A-Z][A-Z0-9_]{3,})=(\S*)", line):
            documented.setdefault(name, value)
    return documented


def test_env_example_lists_every_variable_read_by_the_settings():
    missing = sorted(_variables_read_by_settings() - set(_documented_variables()))
    assert not missing, f"Variables absentes de backend/.env.example : {missing}"


def test_env_example_scan_finds_the_settings_variables():
    # Garde-fou du test précédent : l'analyse doit voir un nombre plausible de variables.
    assert {"DJANGO_SECRET_KEY", "TRUSTED_PROXY_COUNT", "DJANGO_ALLOWED_HOSTS"} <= (
        _variables_read_by_settings()
    )
    assert len(_variables_read_by_settings()) >= 40


@pytest.mark.parametrize("name", SECRET_NAMES + ["SMS_AGGREGATOR_API_KEY", "SMS_OPERATOR_API_KEY"])
def test_env_example_contains_no_secret_value(name):
    assert _documented_variables()[name] == ""


def test_env_example_documents_the_production_settings_module():
    assert "DJANGO_SETTINGS_MODULE" in _documented_variables()


def test_env_example_explains_the_proxy_choice_is_mandatory_in_production():
    text = ENV_EXAMPLE.read_text()
    assert re.search(r"TRUSTED_PROXY_COUNT.*(OBLIGATOIRE|obligatoire)", text, re.S)


def test_prod_env_fixture_matches_the_documented_names():
    assert set(PROD_ENV) - {"DATABASE_URL"} <= set(_documented_variables())


def test_env_example_path_is_inside_backend():
    assert Path(ENV_EXAMPLE).is_file()


# ------------------------------------------------------------------ BE-001-b : bornes exactes (M1)

_ALPHABET = "aZ3kQ9xWm2pL7vTn"  # 16 caractères distincts, sans marqueur de développement
SINGLE_KEY_MINIMUMS = {
    "DJANGO_SECRET_KEY": 50,
    "BLIND_INDEX_KEY": 32,
    "OTP_HASH_KEY": 32,
    "JWT_SIGNING_KEY": 32,
    "SHOP_QR_SIGNING_KEY": 32,
}


def _key(length: int, distinct: int = 16) -> str:
    """Clé de `length` caractères et exactement `distinct` caractères différents."""
    alphabet = _ALPHABET[:distinct]
    key = (alphabet * (length // distinct + 1))[:length]
    assert len(key) == length
    assert len(set(key)) == min(distinct, length)
    return key


@pytest.mark.parametrize(("name", "minimum"), sorted(SINGLE_KEY_MINIMUMS.items()))
def test_prod_refuses_a_key_one_character_below_its_minimum(monkeypatch, name, minimum):
    with pytest.raises(ImproperlyConfigured, match=rf"{name}.*{minimum} caractères"):
        import_prod(monkeypatch, **{name: _key(minimum - 1)})


@pytest.mark.parametrize(("name", "minimum"), sorted(SINGLE_KEY_MINIMUMS.items()))
def test_prod_accepts_a_key_exactly_at_its_minimum(monkeypatch, name, minimum):
    prod = import_prod(monkeypatch, **{name: _key(minimum)})
    assert prod.DEBUG is False


def test_prod_django_secret_key_boundary_is_50_not_32(monkeypatch):
    # 49 caractères refusés même s'ils dépassent le minimum des autres clés (32).
    with pytest.raises(ImproperlyConfigured, match="DJANGO_SECRET_KEY"):
        import_prod(monkeypatch, DJANGO_SECRET_KEY=_key(49))
    assert import_prod(monkeypatch, DJANGO_SECRET_KEY=_key(50)).DEBUG is False


def test_prod_other_keys_accept_32_characters_below_the_secret_key_minimum(monkeypatch):
    # Garde l'asymétrie : 32 suffit pour les clés autres que DJANGO_SECRET_KEY (pas 50).
    assert import_prod(monkeypatch, JWT_SIGNING_KEY=_key(32)).DEBUG is False


def test_prod_refuses_an_encryption_key_entry_one_character_below_the_minimum(monkeypatch):
    second = PROD_SECRETS["FIELD_ENCRYPTION_KEYS"].split(",")[1]
    with pytest.raises(ImproperlyConfigured, match="FIELD_ENCRYPTION_KEYS.*32 caractères"):
        import_prod(monkeypatch, FIELD_ENCRYPTION_KEYS=f"{_key(31)},{second}")


def test_prod_accepts_an_encryption_key_entry_exactly_at_the_minimum(monkeypatch):
    second = PROD_SECRETS["FIELD_ENCRYPTION_KEYS"].split(",")[1]
    prod = import_prod(monkeypatch, FIELD_ENCRYPTION_KEYS=f"{_key(32)},{second}")
    assert prod.DEBUG is False


@pytest.mark.parametrize("name", sorted(SINGLE_KEY_MINIMUMS))
def test_prod_refuses_nine_distinct_characters_in_a_long_enough_key(monkeypatch, name):
    # Longueur largement suffisante (60) : seul le nombre de caractères distincts est en cause.
    with pytest.raises(ImproperlyConfigured, match=rf"{name}.*répétitive"):
        import_prod(monkeypatch, **{name: _key(60, distinct=9)})


@pytest.mark.parametrize("name", sorted(SINGLE_KEY_MINIMUMS))
def test_prod_accepts_ten_distinct_characters_in_a_long_enough_key(monkeypatch, name):
    assert import_prod(monkeypatch, **{name: _key(60, distinct=10)}).DEBUG is False


def test_prod_refuses_nine_distinct_characters_in_an_encryption_key_entry(monkeypatch):
    second = PROD_SECRETS["FIELD_ENCRYPTION_KEYS"].split(",")[1]
    with pytest.raises(ImproperlyConfigured, match="FIELD_ENCRYPTION_KEYS.*répétitive"):
        import_prod(monkeypatch, FIELD_ENCRYPTION_KEYS=f"{_key(60, distinct=9)},{second}")


# ------------------------------------------------------------------ BE-001-b : hôtes vides (M2)


@pytest.mark.parametrize("hosts", ["", " ", " , ", ",,"])
def test_prod_refuses_empty_allowed_hosts(monkeypatch, hosts):
    with pytest.raises(ImproperlyConfigured, match="DJANGO_ALLOWED_HOSTS"):
        import_prod(monkeypatch, DJANGO_ALLOWED_HOSTS=hosts)


def test_prod_refuses_a_missing_allowed_hosts(monkeypatch):
    with pytest.raises(ImproperlyConfigured):
        import_prod(monkeypatch, DJANGO_ALLOWED_HOSTS=None)


# ------------------------------------------------------- BE-001-b : validation dans base.py (M2)


def _import_base(monkeypatch, **env):
    for name, value in env.items():
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)
    monkeypatch.delitem(sys.modules, "config.settings.base", raising=False)
    try:
        return importlib.import_module("config.settings.base")
    finally:
        sys.modules.pop("config.settings.base", None)


@pytest.mark.parametrize("value", ["-1", "6", "9", "abc", "1.5", ""])
def test_base_refuses_an_invalid_trusted_proxy_count_outside_production(monkeypatch, value):
    with pytest.raises(ImproperlyConfigured, match="TRUSTED_PROXY_COUNT"):
        _import_base(monkeypatch, TRUSTED_PROXY_COUNT=value)


@pytest.mark.parametrize(("value", "count"), [("0", 0), ("3", 3), ("5", 5)])
def test_base_accepts_a_valid_trusted_proxy_count(monkeypatch, value, count):
    base = _import_base(monkeypatch, TRUSTED_PROXY_COUNT=value)
    assert count == base.TRUSTED_PROXY_COUNT


def test_base_trusted_proxy_count_defaults_to_zero(monkeypatch):
    assert _import_base(monkeypatch, TRUSTED_PROXY_COUNT=None).TRUSTED_PROXY_COUNT == 0
