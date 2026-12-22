"""Durcissement du QR et du lien court après revue QA (BE-023) : entrées hostiles, jeton canonique,
vecteur de signature, validation de la configuration, collision de code court."""

import itertools

import pytest
from django.core.exceptions import ImproperlyConfigured

from apps.core.exceptions import DomainError
from apps.shops import services
from apps.shops.errors import InvalidQrTokenError
from apps.shops.models import Shop

from .helpers import client_for, make_pro, make_refs
from .test_qr import make_active_shop, qr_data, token_of

pytestmark = pytest.mark.django_db

B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"


@pytest.fixture
def refs():
    return make_refs()


def public_get(path: str):
    client = client_for(None)
    client.raise_request_exception = False  # une 500 doit devenir un échec d'assertion
    return client.get(path)


HOSTILE = [
    "%00",
    "abc%00defg",
    "%C3%A9%C3%A9%C3%A9%C3%A9%C3%A9%C3%A9%C3%A9%C3%A9",  # 8 caractères non ASCII
    "%D9%A1%D9%A2%D9%A3",  # chiffres arabo-indiens
    "a" * 5000,
    "%20",
    "%20%20%20%20%20%20%20%20",
    "k7m2%20xq9",
    "0o1li000",  # alphabet exclu
    "short",
    "toolongcode123",
    "%2e%2e",
    "..",
    "%3Cscript%3E",
]


@pytest.mark.parametrize("raw", HOSTILE)
@pytest.mark.parametrize("prefix", ["s", "q"])
def test_hostile_path_parameters_give_the_same_404_as_unknown(refs, prefix, raw):
    make_active_shop(refs)
    unknown = public_get("/s/zzzzzzzz/" if prefix == "s" else "/q/1.1.AAAAAAAAAAAAAAAAAAAAAA/")
    response = public_get(f"/{prefix}/{raw}/")
    assert response.status_code == 404
    assert response.content == unknown.content


def test_valid_code_in_upper_case_still_resolves(refs):
    shop = make_active_shop(refs)
    assert public_get(f"/s/{shop.short_code.upper()}/").status_code == 302


def test_resolve_short_code_validates_before_querying(refs, django_assert_num_queries):
    with django_assert_num_queries(0):
        for raw in ("\x00", "é" * 8, " " * 8, "x" * 500, "", "ABC"):
            assert services.resolve_short_code(raw) is None


# ------------------------------------------------------------- jeton canonique
def parts(shop):
    shop_id, version, signature = token_of(qr_data(shop)).split(".")
    return shop_id, version, signature


def non_canonical_variants(shop):
    shop_id, version, signature = parts(shop)
    arabic = shop_id.translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))
    last = B64.index(signature[-1])
    # Le 22e caractère ne porte que 4 bits utiles : 3 écritures voisines décodent à l'identique.
    siblings = [B64[(last & ~3) | k] for k in range(4) if B64[(last & ~3) | k] != signature[-1]]
    variants = {
        "unicode digits": f"{arabic}.{version}.{signature}",
        "leading zero id": f"0{shop_id}.{version}.{signature}",
        "many zeros id": f"000{shop_id}.{version}.{signature}",
        "leading zero version": f"{shop_id}.0{version}.{signature}",
        "zero version": f"{shop_id}.0.{signature}",
        "plus sign": f"+{shop_id}.{version}.{signature}",
        "padding": f"{shop_id}.{version}.{signature}==",
        "trailing space": f"{shop_id}.{version}.{signature} ",
        "newline": f"{shop_id}.{version}.{signature}\n",
        "fullwidth digit": f"{shop_id[:-1]}{chr(0xFF10 + int(shop_id[-1]))}.{version}.{signature}",
    }
    for index, sibling in enumerate(siblings):
        variants[f"tail bits {index}"] = f"{shop_id}.{version}.{signature[:-1]}{sibling}"
    return variants


def test_only_one_string_is_valid_for_a_shop_and_version(refs):
    shop = make_active_shop(refs)
    canonical = token_of(qr_data(shop))
    assert services.verify_qr_token(canonical).pk == shop.pk
    for variant in non_canonical_variants(shop).values():
        with pytest.raises(InvalidQrTokenError):
            services.verify_qr_token(variant)


def test_non_canonical_url_variants_are_refused_over_http(refs):
    from urllib.parse import quote

    shop = make_active_shop(refs)
    for name, variant in non_canonical_variants(shop).items():
        response = public_get(f"/q/{quote(variant)}/")
        assert response.status_code == 404, name


def test_read_token_round_trips_to_the_canonical_form(refs):
    from apps.shops import qr

    shop = make_active_shop(refs)
    token = token_of(qr_data(shop))
    parsed = qr.read_token(token)
    assert parsed == (shop.pk, 1)
    assert qr.make_token(*parsed) == token


# ------------------------------------------------------------- vecteur de signature figé
def test_signature_vectors_are_frozen_with_the_test_key(settings):
    """Verrouille le format (préfixe de séparation de domaine inclus) : changer la construction
    invaliderait tous les QR déjà imprimés.

    La clé est posée ici : elle ne dépend plus de l'environnement (compose ou CI)."""
    from apps.shops import qr

    settings.SHOP_QR_SIGNING_KEY = "dev-only-insecure-shop-qr-signing-key-00"

    assert qr.make_token(7, 1) == "7.1.R6fmbhZwvxeQvZ5IKTPKVg"
    assert qr.make_token(123456, 42) == "123456.42.fOGw5bVJzx6fCfhkgFQ77Q"


def test_signature_is_bound_to_the_domain_prefix(settings):
    import base64
    import hashlib
    import hmac

    from apps.shops import qr

    key = settings.SHOP_QR_SIGNING_KEY.encode()
    bare = hmac.new(key, b"7.1", hashlib.sha256).digest()[:16]
    bare_sig = base64.urlsafe_b64encode(bare).decode().rstrip("=")
    assert qr.make_token(7, 1).split(".")[2] != bare_sig


# ------------------------------------------------------------- PUBLIC_BASE_URL
@pytest.mark.parametrize(
    "value",
    [
        "",
        "boutik224.example",
        "//boutik224.example",
        "ftp://boutik224.example",
        "https://",
        "https:///path",
        "https://user:secret@boutik224.example",
        "https://boutik224.example?a=1",
        "https://boutik224.example#frag",
        "https://boutik224.example:notaport",
        "javascript:alert(1)",
        " https://boutik224.example",
    ],
)
def test_invalid_public_base_url_is_refused(settings, value):
    from apps.shops import qr

    settings.PUBLIC_BASE_URL = value
    with pytest.raises(ImproperlyConfigured):
        qr.check_configuration()


@pytest.mark.parametrize(
    "value",
    ["https://boutik224.example", "https://boutik224.example/", "http://localhost:8000"],
)
def test_valid_public_base_url_is_accepted(settings, value):
    from apps.shops import qr

    settings.PUBLIC_BASE_URL = value
    qr.check_configuration()


@pytest.mark.parametrize(
    "value",
    [
        "http://boutik224.example",
        "https://",
        "https://user:pw@boutik224.example",
        "https://boutik224.example?x=1",
        "https://boutik224.example#f",
    ],
)
def test_production_refuses_unsafe_public_base_url(monkeypatch, value):
    import importlib
    import sys

    monkeypatch.setenv("DJANGO_ALLOWED_HOSTS", "boutik224.example")
    monkeypatch.setenv("PUBLIC_BASE_URL", value)
    for module in ("config.settings.prod", "config.settings.base"):
        monkeypatch.delitem(sys.modules, module, raising=False)
    try:
        with pytest.raises(ImproperlyConfigured):
            importlib.import_module("config.settings.prod")
    finally:
        for module in ("config.settings.prod", "config.settings.base"):
            sys.modules.pop(module, None)


# ------------------------------------------------------------- clé de signature
def test_signing_key_must_differ_from_the_field_encryption_keys(settings):
    from apps.shops import qr

    settings.SHOP_QR_SIGNING_KEY = settings.FIELD_ENCRYPTION_KEYS[-1]
    with pytest.raises(ImproperlyConfigured):
        qr.check_configuration()


def test_low_entropy_signing_key_is_refused(settings):
    from apps.shops import qr

    settings.SHOP_QR_SIGNING_KEY = "a" * 40
    with pytest.raises(ImproperlyConfigured):
        qr.check_configuration()


# ------------------------------------------------------------- collision de code court
def force_codes(monkeypatch, codes):
    iterator = itertools.chain(codes, itertools.repeat(None))

    def fake():
        code = next(iterator)
        if code is None:
            from apps.shops import qr

            return qr.generate_short_code()
        return code

    monkeypatch.setattr(Shop._meta.get_field("short_code"), "_get_default", fake)


def test_short_code_collision_is_retried_not_reported_as_existing_shop(refs, monkeypatch):
    taken = make_active_shop(refs).short_code
    force_codes(monkeypatch, [taken, taken])
    try:
        shop = services.create_shop(make_pro("+224622654321"), name="Atelier")
    except DomainError as exc:
        pytest.fail(f"collision non retentée : {exc.code}")
    assert shop.short_code != taken
    assert Shop.objects.filter(short_code=shop.short_code).count() == 1


def test_persistent_collisions_end_with_a_dedicated_error(refs, monkeypatch):
    from apps.shops.errors import ShortCodeUnavailableError

    taken = make_active_shop(refs).short_code
    force_codes(monkeypatch, [taken] * 50)
    with pytest.raises(ShortCodeUnavailableError) as raised:
        services.create_shop(make_pro("+224622654321"), name="Atelier")
    assert raised.value.code == "short_code_unavailable"
    assert raised.value.status_code == 503
    assert not Shop.objects.filter(name="Atelier").exists()


def test_second_shop_for_the_same_owner_is_still_shop_exists(refs):
    from apps.shops.errors import ShopAlreadyExistsError

    owner = make_pro()
    services.create_shop(owner, name="Atelier")
    with pytest.raises(ShopAlreadyExistsError):
        services.create_shop(owner, name="Autre")
