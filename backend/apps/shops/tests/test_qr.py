"""QR code et lien court de la vitrine (BE-023, F-12).

Le QR encode `{PUBLIC_BASE_URL}/q/<jeton signé>` ; le lien court de partage est
`{PUBLIC_BASE_URL}/s/<code>` (stable après rotation du jeton).
"""

import io
import threading

import pytest
import segno
from django.core.exceptions import ImproperlyConfigured
from django.db import connection

from apps.core.log_filters import redact_text
from apps.core.models import OutboxEvent
from apps.shops import services
from apps.shops.models import Shop

from .helpers import OTHER_PHONE, PHOTO_KEY, client_for, make_pro, make_refs, shop_url

pytestmark = pytest.mark.django_db

BASE = "https://boutik224.test"
ALPHABET = set("23456789abcdefghjkmnpqrstuvwxyz")


@pytest.fixture
def refs():
    return make_refs()


def make_active_shop(refs, owner=None) -> Shop:
    owner = owner or make_pro()
    shop = services.create_shop(
        owner, name="Atelier Mariama", trades=[refs["trade"]], quartier=refs["quartier"]
    )
    services.add_photo(owner, shop, PHOTO_KEY.format(shop_id=shop.pk))
    services.activate_shop(owner, shop)
    shop.refresh_from_db()
    return shop


def qr_info(shop, user=None):
    return client_for(user or shop.owner).get(shop_url(shop.pk, "qr/"))


def qr_data(shop) -> dict:
    response = qr_info(shop)
    assert response.status_code == 200, response.content
    return response.json()


def token_of(info: dict) -> str:
    return info["qr_url"].rsplit("/q/", 1)[1].rstrip("/")


def resolve_token(token: str):
    return client_for(None).get(f"/q/{token}/")


def resolve_short(code: str):
    return client_for(None).get(f"/s/{code}/")


def flip_last_char(value: str) -> str:
    return value[:-1] + ("A" if value[-1] != "A" else "B")


# ------------------------------------------------------------- génération (propriétaire)
def test_owner_gets_short_link_and_qr_url(refs):
    shop = make_active_shop(refs)
    response = qr_info(shop)
    assert response.status_code == 200, response.content
    body = response.json()
    assert len(body["short_code"]) == 8
    assert set(body["short_code"]) <= ALPHABET
    assert body["short_url"] == f"{BASE}/s/{body['short_code']}/"
    assert body["qr_url"].startswith(f"{BASE}/q/")
    assert body["qr_url"].endswith("/")
    assert body["version"] == 1
    assert body["rotated_at"] is None
    assert response["Cache-Control"] == "no-store"


def test_qr_info_is_stable_between_calls(refs):
    shop = make_active_shop(refs)
    assert qr_data(shop) == qr_data(shop)


def test_every_shop_has_a_distinct_short_code(refs):
    codes = {make_active_shop(refs, make_pro(f"+2246221234{n:02d}")).short_code for n in range(5)}
    assert len(codes) == 5


def test_owner_can_get_qr_before_activation(refs):
    shop = services.create_shop(make_pro(), name="Atelier")
    assert qr_info(shop).status_code == 200


def test_qr_requires_authentication(refs):
    shop = make_active_shop(refs)
    assert client_for(None).get(shop_url(shop.pk, "qr/")).status_code == 401
    assert client_for(None).post(shop_url(shop.pk, "qr/rotate/")).status_code == 401


def test_other_user_cannot_read_the_qr(refs):
    shop = make_active_shop(refs)
    response = qr_info(shop, make_pro(OTHER_PHONE))
    assert response.status_code == 403
    assert response.json()["code"] == "not_owner"
    assert "qr_url" not in response.json()


def test_unknown_shop_is_404(refs):
    owner = make_pro()
    assert client_for(owner).get(shop_url(999999, "qr/")).status_code == 404


def test_closed_shop_has_no_qr(refs):
    shop = make_active_shop(refs)
    Shop.objects.filter(pk=shop.pk).update(status=Shop.Status.CLOSED)
    response = qr_info(shop)
    assert response.status_code == 409
    assert response.json()["code"] == "invalid_transition"


# ------------------------------------------------------------- images PNG / SVG
def expected_image(url: str, kind: str) -> bytes:
    buffer = io.BytesIO()
    segno.make(url, error="m").save(buffer, kind=kind, scale=8, border=4)
    return buffer.getvalue()


def test_png_image_encodes_the_qr_url(refs):
    shop = make_active_shop(refs)
    info = qr_data(shop)
    response = client_for(shop.owner).get(shop_url(shop.pk, "qr/image.png"))
    assert response.status_code == 200
    assert response["Content-Type"] == "image/png"
    assert response["Cache-Control"] == "no-store"
    assert response.content[:8] == b"\x89PNG\r\n\x1a\n"
    assert response.content == expected_image(info["qr_url"], "png")


def test_svg_image_encodes_the_qr_url(refs):
    shop = make_active_shop(refs)
    info = qr_data(shop)
    response = client_for(shop.owner).get(shop_url(shop.pk, "qr/image.svg"))
    assert response.status_code == 200
    assert response["Content-Type"] == "image/svg+xml"
    assert b"<svg" in response.content
    assert response.content == expected_image(info["qr_url"], "svg")


def test_image_ignores_the_accept_header(refs):
    shop = make_active_shop(refs)
    response = client_for(shop.owner).get(
        shop_url(shop.pk, "qr/image.png"), HTTP_ACCEPT="image/png"
    )
    assert response.status_code == 200


def test_image_is_owner_only(refs):
    shop = make_active_shop(refs)
    assert client_for(None).get(shop_url(shop.pk, "qr/image.png")).status_code == 401
    other = client_for(make_pro(OTHER_PHONE)).get(shop_url(shop.pk, "qr/image.svg"))
    assert other.status_code == 403
    assert other.json()["code"] == "not_owner"


def test_image_changes_after_rotation(refs):
    shop = make_active_shop(refs)
    client = client_for(shop.owner)
    before = client.get(shop_url(shop.pk, "qr/image.svg")).content
    client.post(shop_url(shop.pk, "qr/rotate/"))
    assert client.get(shop_url(shop.pk, "qr/image.svg")).content != before


# ------------------------------------------------------------- jeton : résolution et refus
def test_qr_token_redirects_to_the_shop_page(refs):
    shop = make_active_shop(refs)
    response = resolve_token(token_of(qr_data(shop)))
    assert response.status_code == 302
    assert response["Location"] == f"{BASE}/shops/{shop.pk}"
    assert response["Referrer-Policy"] == "no-referrer"
    assert response["Cache-Control"] == "no-store"


def test_redirect_target_never_comes_from_the_host_header(refs, settings):
    settings.ALLOWED_HOSTS = [
        "*"
    ]  # le Host forgé atteint la vue : la cible ne doit pas en dépendre
    shop = make_active_shop(refs)
    token = token_of(qr_data(shop))
    response = client_for(None).get(f"/q/{token}/", HTTP_HOST="evil.example")
    assert response["Location"] == f"{BASE}/shops/{shop.pk}"
    response = client_for(None).get(
        f"/s/{shop.short_code}/", HTTP_HOST="evil.example", HTTP_X_FORWARDED_HOST="evil.example"
    )
    assert response["Location"] == f"{BASE}/shops/{shop.pk}"


def test_tampered_signature_is_refused(refs):
    shop = make_active_shop(refs)
    token = token_of(qr_data(shop))
    response = resolve_token(flip_last_char(token))
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_token_of_another_shop_cannot_be_retargeted(refs):
    first = make_active_shop(refs)
    second = make_active_shop(refs, make_pro(OTHER_PHONE))
    _, version, signature = token_of(qr_info(first).json()).split(".")
    assert resolve_token(f"{second.pk}.{version}.{signature}").status_code == 404


def test_tampered_version_is_refused(refs):
    shop = make_active_shop(refs)
    shop_id, _, signature = token_of(qr_data(shop)).split(".")
    assert resolve_token(f"{shop_id}.2.{signature}").status_code == 404


@pytest.mark.parametrize(
    "garbage",
    ["", "abc", "1.1", "1.1.", "a.b.c", "1.1.AAAA", "1.1.é", "-1.1.AAAA", "1." * 40, "9" * 200],
)
def test_malformed_tokens_are_404_not_500(refs, garbage):
    make_active_shop(refs)
    assert resolve_token(garbage or "x").status_code == 404


def test_token_signed_with_another_key_is_refused(refs, settings):
    shop = make_active_shop(refs)
    token = token_of(qr_data(shop))
    settings.SHOP_QR_SIGNING_KEY = "another-signing-key-0123456789-abcdefghij"
    assert resolve_token(token).status_code == 404


# ------------------------------------------------------------- rotation
def test_rotation_revokes_the_old_token_and_keeps_the_short_link(refs):
    shop = make_active_shop(refs)
    old = qr_data(shop)
    response = client_for(shop.owner).post(shop_url(shop.pk, "qr/rotate/"))
    assert response.status_code == 200, response.content
    new = response.json()
    assert new["version"] == 2
    assert new["rotated_at"] is not None
    assert new["qr_url"] != old["qr_url"]
    assert new["short_code"] == old["short_code"]
    assert new["short_url"] == old["short_url"]
    assert qr_data(shop) == new
    assert resolve_token(token_of(old)).status_code == 404
    assert resolve_token(token_of(new)).status_code == 302
    assert resolve_short(old["short_code"]).status_code == 302


def test_rotation_is_owner_only(refs):
    shop = make_active_shop(refs)
    response = client_for(make_pro(OTHER_PHONE)).post(shop_url(shop.pk, "qr/rotate/"))
    assert response.status_code == 403
    assert response.json()["code"] == "not_owner"
    shop.refresh_from_db()
    assert shop.qr_version == 1


def test_rotation_on_closed_shop_is_refused(refs):
    shop = make_active_shop(refs)
    Shop.objects.filter(pk=shop.pk).update(status=Shop.Status.CLOSED)
    response = client_for(shop.owner).post(shop_url(shop.pk, "qr/rotate/"))
    assert response.status_code == 409
    assert response.json()["code"] == "invalid_transition"


def test_rotation_publishes_an_event_without_the_token(refs):
    shop = make_active_shop(refs)
    body = client_for(shop.owner).post(shop_url(shop.pk, "qr/rotate/")).json()
    events = list(OutboxEvent.objects.filter(event_type="shop.qr_rotated"))
    assert len(events) == 1
    assert events[0].payload == {"shop_id": shop.pk, "version": 2}
    assert token_of(body) not in str(events[0].payload)


@pytest.mark.django_db(transaction=True)
def test_concurrent_rotations_are_serialized(refs):
    shop = make_active_shop(refs)
    results, errors = [], []
    barrier = threading.Barrier(2)

    def rotate():
        try:
            barrier.wait()
            results.append(services.rotate_qr(shop.owner, shop).version)
        except Exception as exc:  # noqa: BLE001 - remonté dans l'assertion
            errors.append(exc)
        finally:
            connection.close()

    threads = [threading.Thread(target=rotate) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not errors, errors
    assert sorted(results) == [2, 3]
    shop.refresh_from_db()
    assert shop.qr_version == 3


# ------------------------------------------------------------- lien court
def test_short_link_redirects_to_the_shop_page(refs):
    shop = make_active_shop(refs)
    response = resolve_short(shop.short_code)
    assert response.status_code == 302
    assert response["Location"] == f"{BASE}/shops/{shop.pk}"


def test_short_link_is_case_insensitive(refs):
    shop = make_active_shop(refs)
    assert resolve_short(shop.short_code.upper()).status_code == 302


def test_unknown_short_link_is_404(refs):
    response = resolve_short("zzzzzzzz")
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


@pytest.mark.parametrize("status", [S for S in Shop.Status if S != Shop.Status.ACTIVE])
def test_inactive_shop_is_not_revealed(refs, status):
    shop = make_active_shop(refs)
    token = token_of(qr_data(shop))
    unknown = resolve_short("zzzzzzzz")
    Shop.objects.filter(pk=shop.pk).update(status=status)
    short = resolve_short(shop.short_code)
    by_token = resolve_token(token)
    assert short.status_code == by_token.status_code == 404
    assert short.content == unknown.content
    assert "Location" not in short and "Location" not in by_token


def test_suspension_is_reversible_for_the_same_token(refs):
    shop = make_active_shop(refs)
    token = token_of(qr_data(shop))
    services.suspend_shop(shop.pk)
    assert resolve_token(token).status_code == 404
    services.reinstate_shop(shop.pk)
    assert resolve_token(token).status_code == 302


def test_public_links_are_rate_limited_per_ip(refs, settings):
    settings.SHOP_LINK_IP_LIMIT = 3
    settings.SHOP_LINK_IP_WINDOW_SECONDS = 60
    codes = [resolve_short("zzzzzzzz").status_code for _ in range(5)]
    assert codes == [404, 404, 404, 429, 429]
    limited = resolve_token("1.1.AAAA")
    assert limited.status_code == 429
    assert limited["Retry-After"]
    assert limited.json()["code"] == "rate_limited"


# ------------------------------------------------------------- service de vérification (BE-032)
def test_verify_qr_token_returns_the_shop(refs):
    shop = make_active_shop(refs)
    token = token_of(qr_data(shop))
    assert services.verify_qr_token(token).pk == shop.pk


def test_verify_qr_token_refuses_tampered_revoked_and_inactive_tokens(refs):
    from apps.shops.errors import InvalidQrTokenError

    shop = make_active_shop(refs)
    token = token_of(qr_data(shop))
    with pytest.raises(InvalidQrTokenError):
        services.verify_qr_token(flip_last_char(token))
    services.rotate_qr(shop.owner, shop)
    with pytest.raises(InvalidQrTokenError) as revoked:
        services.verify_qr_token(token)
    assert revoked.value.code == "invalid_qr_token"
    assert revoked.value.status_code == 400
    assert token not in str(revoked.value.details)
    Shop.objects.filter(pk=shop.pk).update(status=Shop.Status.SUSPENDED)
    fresh = token_of(qr_data(shop))
    with pytest.raises(InvalidQrTokenError):
        services.verify_qr_token(fresh)


# ------------------------------------------------------------- configuration et journaux
def test_signing_key_too_short_is_refused(settings):
    from apps.shops import qr

    settings.SHOP_QR_SIGNING_KEY = "trop-court"
    with pytest.raises(ImproperlyConfigured):
        qr.check_configuration()


def test_signing_key_must_differ_from_other_keys(settings):
    from apps.shops import qr

    settings.SHOP_QR_SIGNING_KEY = settings.JWT_SIGNING_KEY
    with pytest.raises(ImproperlyConfigured):
        qr.check_configuration()


def test_test_configuration_is_valid():
    from apps.shops import qr

    qr.check_configuration()


def test_tokens_are_masked_in_logs(refs):
    shop = make_active_shop(refs)
    token = token_of(qr_data(shop))
    line = f'"GET /q/{token}/ HTTP/1.1" 302 0'
    assert token not in redact_text(line)
    assert "/q/" in redact_text(line)
    assert token not in redact_text(f"Not Found: /q/{token}/")
    assert shop.short_code in redact_text(f"GET /s/{shop.short_code}/")  # public, non secret


# ------------------------------------------------------------- migration
@pytest.mark.django_db(transaction=True)
def test_migration_backfills_existing_shops_and_is_reversible():
    from django.db.migrations.executor import MigrationExecutor

    def migrate(targets):
        executor = MigrationExecutor(connection)
        executor.migrate(targets)
        return executor.loader.project_state(targets).apps

    leaf = MigrationExecutor(connection).loader.graph.leaf_nodes()
    before = migrate([("shops", "0001_initial")])
    shop_model = before.get_model("shops", "Shop")
    owners = [make_pro(f"+2246221234{n:02d}") for n in range(3)]
    for owner in owners:
        shop_model.objects.create(owner_id=owner.pk, name="Ancienne vitrine")
    try:
        after = migrate([("shops", "0002_shop_qr")])
        rows = list(
            after.get_model("shops", "Shop").objects.values_list("short_code", "qr_version")
        )
        assert len(rows) == 3
        assert len({code for code, _ in rows}) == 3
        assert all(
            len(code) == 8 and set(code) <= ALPHABET and version == 1 for code, version in rows
        )
        back = migrate([("shops", "0001_initial")])
        assert back.get_model("shops", "Shop").objects.count() == 3
    finally:
        migrate([("shops", "0001_initial")]).get_model("shops", "Shop").objects.all().delete()
        migrate(leaf)


def test_link_quota_fails_open_when_redis_is_down(refs, monkeypatch):
    import redis

    shop = make_active_shop(refs)

    def broken(*args, **kwargs):
        raise redis.RedisError("down")

    monkeypatch.setattr(services, "hit", broken)
    assert resolve_short(shop.short_code).status_code == 302


def test_token_is_masked_by_the_real_console_handler(refs):
    from apps.core.tests.log_helpers import console_capture

    shop = make_active_shop(refs)
    token = token_of(qr_data(shop))
    logger, stream = console_capture("django.server")
    logger.info('"GET /q/%s/ HTTP/1.1" 302 0', token)
    assert token not in stream.getvalue()
    assert "/q/[REDACTED]/" in stream.getvalue()


@pytest.mark.parametrize(
    ("overrides", "fails"),
    [
        ({"PUBLIC_BASE_URL": "http://boutik224.example"}, True),
        ({"PUBLIC_BASE_URL": "https://boutik224.example"}, False),
        ({"PUBLIC_BASE_URL": None}, True),
        ({"SHOP_QR_SIGNING_KEY": None}, True),
    ],
)
def test_production_requires_public_url_in_https_and_a_signing_key(monkeypatch, overrides, fails):
    import importlib
    import sys

    env = {"DJANGO_ALLOWED_HOSTS": "boutik224.example", "PUBLIC_BASE_URL": "https://x.example"}
    env.update(overrides)
    for name in ("PUBLIC_BASE_URL", "SHOP_QR_SIGNING_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("SHOP_QR_SIGNING_KEY", "prod-shop-qr-signing-key-0123456789abcdef")
    for name, value in env.items():
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)
    for module in ("config.settings.prod", "config.settings.base"):
        monkeypatch.delitem(sys.modules, module, raising=False)
    try:
        if fails:
            with pytest.raises(ImproperlyConfigured):
                importlib.import_module("config.settings.prod")
        else:
            assert importlib.import_module("config.settings.prod").PUBLIC_BASE_URL.startswith(
                "https://"
            )
    finally:
        for module in ("config.settings.prod", "config.settings.base"):
            sys.modules.pop(module, None)
