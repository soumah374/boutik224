"""RGPD : l'anonymisation d'un compte efface sa galerie (légendes comprises)."""

import pytest

from apps.accounts import services as account_services
from apps.accounts.models import User
from apps.listings.models import Media
from apps.shops import events
from apps.shops.models import Shop, ShopRealization

from .factories import ActiveShopFactory
from .test_realizations import add, captions, listing

pytestmark = pytest.mark.django_db


def test_anonymizing_the_owner_deletes_the_gallery_and_only_that_one():
    shop, other = ActiveShopFactory(), ActiveShopFactory()
    add(shop, caption="Chez moi")
    add(other, caption="Autre")
    account_services.anonymize_account(shop.owner)
    assert not ShopRealization.objects.filter(shop=shop).exists()
    assert captions(listing(other)) == ["Autre"]


def test_the_consumer_erases_a_shop_left_behind_and_can_be_replayed():
    """Filet de sécurité : compte anonymisé par une version qui ne vidait pas la vitrine."""
    shop = ActiveShopFactory()
    add(shop, caption="Chez moi")
    User.objects.filter(pk=shop.owner_id).update(anonymized_at=shop.created_at)
    for _ in range(2):
        events.on_account_anonymized("evt-x", {"user_id": shop.owner_id})
    assert Shop.objects.get(pk=shop.pk).status == Shop.Status.CLOSED
    assert not ShopRealization.objects.filter(shop=shop).exists()


def test_a_purged_media_disappears_from_the_public_gallery_even_before_the_event():
    shop = ActiveShopFactory()
    add(shop, caption="a")
    add(shop, caption="b")
    Media.objects.get(
        pk=ShopRealization.objects.get(shop=shop, caption="a").media_id
    ).transition_to(Media.Status.DELETED)
    assert captions(listing(shop)) == ["b"]
