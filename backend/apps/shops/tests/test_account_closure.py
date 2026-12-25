"""BE-015-a : la vitrine d'un compte supprimé est fermée et vidée dès la réponse 204."""

import json

import pytest

from apps.accounts import services as account_services
from apps.core.models import OutboxEvent
from apps.shops import services
from apps.shops.errors import InvalidQrTokenError, InvalidShopTransitionError
from apps.shops.models import Shop, ShopPhoto, ShopRealization

from .factories import (
    ActiveShopFactory,
    ShopFactory,
    ShopPhotoFactory,
    ShopRealizationFactory,
)
from .helpers import client_for, shop_url

pytestmark = pytest.mark.django_db

ME_URL = "/api/v1/me/"
NAME = "Atelier Kadiatou Sylla"
PHONE = "+224622998877"
WHATSAPP = "+224664112299"
SECRETS = (NAME, "Sylla", PHONE, WHATSAPP, "622998877", "664112299")


def full_shop(**kwargs):
    from django.contrib.gis.geos import Point

    shop = ActiveShopFactory(
        name=NAME,
        description="Chez Kadiatou Sylla, à Almamya",
        phone=PHONE,
        whatsapp_phone=WHATSAPP,
        location=Point(-13.7122, 9.5092, srid=4326),
        opening_hours={"mon": [["08:00", "18:00"]]},
        **kwargs,
    )
    ShopRealizationFactory(shop=shop, position=0, caption="Chez Kadiatou Sylla")
    return shop


def delete_account(shop):
    response = client_for(shop.owner).delete(ME_URL)
    assert response.status_code == 204, response.content


def assert_emptied(shop_id):
    shop = Shop.objects.get(pk=shop_id)
    assert shop.status == Shop.Status.CLOSED
    assert shop.name == ""
    assert shop.description == ""
    assert shop.phone == ""
    assert shop.whatsapp_phone == ""
    assert shop.quartier_id is None
    assert shop.location is None
    assert shop.opening_hours == {}
    assert not shop.trades.exists()
    assert not ShopPhoto.objects.filter(shop=shop).exists()
    assert not ShopRealization.objects.filter(shop=shop).exists()


# Aucun handler d'événement n'est exécuté ici : la disparition ne dépend pas du relais.
def test_the_public_shop_is_gone_as_soon_as_the_account_is_deleted():
    shop = full_shop()
    assert client_for(None).get(shop_url(shop.pk)).status_code == 200
    delete_account(shop)
    response = client_for(None).get(shop_url(shop.pk))
    assert response.status_code == 404
    assert all(secret not in response.content.decode() for secret in SECRETS)
    assert client_for(None).get(shop_url(shop.pk, "realizations/")).status_code == 404


def test_the_short_link_and_the_qr_no_longer_redirect():
    shop = full_shop()
    links = services.get_qr_links(shop.owner, shop)
    short_path = f"/s/{shop.short_code}/"
    qr_path = "/q/" + links.qr_url.rstrip("/").rsplit("/", 1)[1] + "/"
    assert client_for(None).get(short_path).status_code == 302
    assert client_for(None).get(qr_path).status_code == 302
    delete_account(shop)
    assert client_for(None).get(short_path).status_code == 404
    assert client_for(None).get(qr_path).status_code == 404
    with pytest.raises(InvalidQrTokenError):
        services.verify_qr_token(links.qr_url.rstrip("/").rsplit("/", 1)[1])


def test_every_personal_field_is_erased_in_the_database():
    shop = full_shop()
    delete_account(shop)
    assert_emptied(shop.pk)


def test_the_row_and_its_identifiers_are_kept_for_other_modules():
    shop = full_shop()
    delete_account(shop)
    kept = Shop.objects.get(pk=shop.pk)
    assert (kept.owner_id, kept.short_code) == (shop.owner_id, shop.short_code)
    assert kept.created_at == shop.created_at


@pytest.mark.parametrize(
    "status",
    [
        Shop.Status.REGISTERED,
        Shop.Status.PHONE_VERIFIED,
        Shop.Status.ACTIVE,
        Shop.Status.SUSPENDED,
        Shop.Status.CLOSED,
    ],
)
def test_the_shop_is_closed_and_emptied_from_every_state(status):
    shop = full_shop() if status != Shop.Status.REGISTERED else ShopFactory(name=NAME, phone=PHONE)
    if status == Shop.Status.PHONE_VERIFIED:
        Shop.objects.filter(pk=shop.pk).update(status=status)
    elif status == Shop.Status.SUSPENDED:
        services.suspend_shop(shop.pk)
    elif status == Shop.Status.CLOSED:
        shop.transition_to(status)
    ShopPhotoFactory(shop=shop)
    delete_account(shop)
    assert_emptied(shop.pk)


def test_the_closure_is_announced_once_without_personal_data():
    shop = full_shop()
    delete_account(shop)
    changes = OutboxEvent.objects.filter(
        event_type="shop.status_changed", payload__shop_id=shop.pk, payload__to="closed"
    )
    assert changes.count() == 1
    payloads = json.dumps(list(OutboxEvent.objects.values_list("payload", flat=True)))
    assert all(secret not in payloads for secret in SECRETS)


def test_no_personal_data_is_logged(caplog):
    caplog.set_level("DEBUG")
    shop = full_shop()
    delete_account(shop)
    assert all(secret not in caplog.text for secret in SECRETS)


def test_other_shops_are_untouched():
    shop, other = full_shop(), ActiveShopFactory(name="Voisin", phone="+224655000111")
    delete_account(shop)
    other.refresh_from_db()
    assert (other.status, other.name, other.phone) == ("active", "Voisin", "+224655000111")
    assert other.photos.exists()


def test_an_account_without_a_shop_is_still_deleted():
    from apps.accounts.tests.factories import ProUserFactory

    user = ProUserFactory(verified=True)
    assert client_for(user).delete(ME_URL).status_code == 204


def test_a_failure_while_emptying_the_shop_keeps_the_account(monkeypatch):
    """Jamais de compte « supprimé » avec une vitrine encore publique : tout ou rien."""
    shop = full_shop()

    def boom(*args, **kwargs):
        raise RuntimeError("panne")

    monkeypatch.setattr(services, "erase_owner_shop", boom, raising=False)
    with pytest.raises(RuntimeError):
        account_services.anonymize_account(shop.owner)
    shop.owner.refresh_from_db()
    assert shop.owner.anonymized_at is None
    assert Shop.objects.get(pk=shop.pk).status == Shop.Status.ACTIVE


def test_a_closed_shop_cannot_be_reopened_by_moderation():
    shop = full_shop()
    services.suspend_shop(shop.pk)
    delete_account(shop)
    with pytest.raises(InvalidShopTransitionError):
        services.reinstate_shop(shop.pk)
    with pytest.raises(InvalidShopTransitionError):
        services.suspend_shop(shop.pk)
