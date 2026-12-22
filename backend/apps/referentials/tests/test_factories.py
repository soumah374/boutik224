import pytest

from apps.referentials.models import Category, Commune, Quartier, Trade
from apps.referentials.tests.factories import (
    CategoryFactory,
    CommuneFactory,
    QuartierFactory,
    TradeFactory,
)

pytestmark = pytest.mark.django_db


def test_commune_and_quartier_are_linked_with_unique_codes():
    quartier = QuartierFactory()
    other = QuartierFactory()
    assert isinstance(quartier.commune, Commune)
    assert quartier.code != other.code
    assert Quartier.objects.count() == 2


def test_quartier_can_share_a_commune():
    commune = CommuneFactory()
    QuartierFactory.create_batch(2, commune=commune)
    assert commune.quartiers.count() == 2


def test_category_tree_has_two_levels():
    child = CategoryFactory(parent=CategoryFactory())
    child.full_clean()
    assert Category.objects.count() == 2


def test_trade_factory():
    trade = TradeFactory()
    assert Trade.objects.get() == trade
