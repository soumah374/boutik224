"""Factories des référentiels (BE-002-a)."""

import factory
from django.contrib.gis.geos import Point
from factory.django import DjangoModelFactory

from apps.referentials.models import Category, Commune, Quartier, Trade


class CommuneFactory(DjangoModelFactory):
    class Meta:
        model = Commune

    code = factory.Sequence(lambda n: f"commune-{n}")
    name = factory.Sequence(lambda n: f"Commune {n}")
    centroid = factory.LazyFunction(lambda: Point(-13.71, 9.51))


class QuartierFactory(DjangoModelFactory):
    class Meta:
        model = Quartier

    code = factory.Sequence(lambda n: f"quartier-{n}")
    name = factory.Sequence(lambda n: f"Quartier {n}")
    commune = factory.SubFactory(CommuneFactory)


class CategoryFactory(DjangoModelFactory):
    class Meta:
        model = Category

    code = factory.Sequence(lambda n: f"categorie-{n}")
    name = factory.Sequence(lambda n: f"Catégorie {n}")
    parent = None


class TradeFactory(DjangoModelFactory):
    class Meta:
        model = Trade

    code = factory.Sequence(lambda n: f"metier-{n}")
    name = factory.Sequence(lambda n: f"Métier {n}")
