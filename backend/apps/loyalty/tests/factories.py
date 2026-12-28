"""Factories de la fidélité (BE-040)."""

import factory
from factory.django import DjangoModelFactory

from apps.accounts.tests.factories import UserFactory
from apps.loyalty.models import Card, Program, ProgramVersion
from apps.shops.tests.factories import ActiveShopFactory


class ProgramFactory(DjangoModelFactory):
    class Meta:
        model = Program

    shop = factory.SubFactory(ActiveShopFactory)
    kind = Program.Kind.STAMPS


class ProgramVersionFactory(DjangoModelFactory):
    class Meta:
        model = ProgramVersion

    program = factory.SubFactory(ProgramFactory)
    number = 1
    goal = 10
    reward = "Un service offert"
    points_per_visit = 1


class CardFactory(DjangoModelFactory):
    class Meta:
        model = Card

    version = factory.SubFactory(ProgramVersionFactory)
    shop = factory.SelfAttribute("version.program.shop")
    client = factory.SubFactory(UserFactory, verified=True)
