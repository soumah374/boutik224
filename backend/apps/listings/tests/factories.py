"""Factories des médias (BE-002-b).

`ReadyMediaFactory` passe par `Media.transition_to` (machine d'états), jamais par un `status=`
forcé. Rien n'est écrit dans le stockage : pour tester les fichiers, utiliser la fixture `s3`.
"""

import uuid

import factory
from factory.django import DjangoModelFactory

from apps.accounts.tests.factories import ProUserFactory
from apps.listings.models import Listing, Media
from apps.referentials.tests.factories import CategoryFactory
from apps.shops.tests.factories import ActiveShopFactory


class MediaFactory(DjangoModelFactory):
    class Meta:
        model = Media

    id = factory.LazyFunction(uuid.uuid4)
    owner = factory.SubFactory(ProUserFactory, verified=True)
    content_type = "image/jpeg"
    declared_size = 100_000
    original_key = factory.LazyAttribute(lambda o: f"uploads/{o.owner.pk}/{o.id}")


class ReadyMediaFactory(MediaFactory):
    width = 1600
    height = 1200

    @classmethod
    def _create(cls, model_class, *args, **kwargs):
        media = super()._create(model_class, *args, **kwargs)
        media.transition_to(Media.Status.UPLOADED)
        media.transition_to(Media.Status.READY)
        return media


class ListingFactory(DjangoModelFactory):
    """Brouillon minimal. Les autres états s'obtiennent par les services, pas par `status=`."""

    class Meta:
        model = Listing

    shop = factory.SubFactory(ActiveShopFactory)
    kind = "product"
    title = factory.Sequence(lambda n: f"Annonce {n}")
    price = 150_000
    category = factory.SubFactory(CategoryFactory)
