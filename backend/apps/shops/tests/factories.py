"""Factories des vitrines (BE-002-a).

`ActiveShopFactory` passe par `Shop.transition_to` (machine d'états), jamais par un `status=`
forcé : une vitrine « active » de test respecte les mêmes règles qu'en production.
"""

import uuid
from typing import cast

import factory
from factory.django import DjangoModelFactory

from apps.accounts.tests.factories import ProUserFactory
from apps.listings.models import Media
from apps.referentials.tests.factories import QuartierFactory, TradeFactory
from apps.shops.models import Shop, ShopPhoto, ShopRealization


class ShopFactory(DjangoModelFactory):
    class Meta:
        model = Shop
        skip_postgeneration_save = True

    owner = factory.SubFactory(ProUserFactory, verified=True)
    name = factory.Sequence(lambda n: f"Atelier {n}")

    @factory.post_generation
    def trades(self, create, extracted, **kwargs):
        if create and extracted:
            self.trades.set(extracted)


def _ready_media_of(shop: Shop) -> uuid.UUID:
    # Import tardif : les factories des médias dépendent de celles des vitrines.
    from apps.listings.tests.factories import ReadyMediaFactory

    return cast(Media, ReadyMediaFactory(owner=shop.owner)).pk


class ShopPhotoFactory(DjangoModelFactory):
    class Meta:
        model = ShopPhoto

    shop = factory.SubFactory(ShopFactory)
    media_id = factory.LazyAttribute(lambda o: _ready_media_of(o.shop))
    storage_key = factory.LazyAttribute(lambda o: str(o.media_id))
    position = factory.Sequence(lambda n: n)


class ShopRealizationFactory(DjangoModelFactory):
    class Meta:
        model = ShopRealization

    shop = factory.SubFactory(ShopFactory)
    media_id = factory.LazyFunction(uuid.uuid4)
    position = factory.Sequence(lambda n: n % 30)


class ActiveShopFactory(ShopFactory):
    quartier = factory.SubFactory(QuartierFactory)

    @classmethod
    def _create(cls, model_class, *args, **kwargs):
        shop = super()._create(model_class, *args, **kwargs)
        shop.trades.add(TradeFactory())
        ShopPhotoFactory(shop=shop)
        shop.transition_to(Shop.Status.PHONE_VERIFIED)
        shop.transition_to(Shop.Status.ACTIVE)
        return shop
