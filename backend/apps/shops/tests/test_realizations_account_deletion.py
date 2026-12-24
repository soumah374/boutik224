"""RGPD : l'anonymisation d'un compte efface sa galerie (légendes comprises)."""

import importlib

import pytest

from apps.accounts import services as account_services
from apps.core.events import clear_handlers, handlers_for
from apps.listings import events as listing_events
from apps.listings.models import Media
from apps.shops import events
from apps.shops.models import ShopRealization

from .factories import ActiveShopFactory
from .test_realizations import add, captions, listing

pytestmark = pytest.mark.django_db


def anonymized_handlers():
    """Registre reconstruit : d'autres tests le vident (`clear_handlers`)."""
    clear_handlers()
    importlib.reload(events)
    importlib.reload(listing_events)
    return handlers_for("account.anonymized")


def shop_handlers():
    return [h for h in anonymized_handlers() if h.__module__ == events.__name__]


def test_anonymizing_the_owner_deletes_the_gallery_and_only_that_one():
    shop, other = ActiveShopFactory(), ActiveShopFactory()
    add(shop, caption="Chez moi")
    add(other, caption="Autre")
    account_services.anonymize_account(shop.owner)
    handlers = shop_handlers()
    assert handlers, "le module shops doit consommer account.anonymized"
    for _ in range(2):  # rejouable
        for handler in handlers:
            handler("evt-x", {"user_id": shop.owner_id})
    assert not ShopRealization.objects.filter(shop=shop).exists()
    assert captions(listing(other)) == ["Autre"]


def test_a_purged_media_disappears_from_the_public_gallery_even_before_the_event():
    shop = ActiveShopFactory()
    add(shop, caption="a")
    add(shop, caption="b")
    Media.objects.get(
        pk=ShopRealization.objects.get(shop=shop, caption="a").media_id
    ).transition_to(Media.Status.DELETED)
    assert captions(listing(shop)) == ["b"]
