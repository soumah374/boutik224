"""Factories des ambassadeurs. Le rattachement passe par les services, comme en production."""

from typing import cast

from django.contrib.gis.geos import Point

from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from apps.ambassadors import services
from apps.referentials.tests.factories import QuartierFactory, TradeFactory
from apps.shops import services as shop_services
from apps.shops.tests.factories import ShopFactory, ShopPhotoFactory


def make_admin() -> User:
    return cast(User, UserFactory(role=User.Role.ADMIN, verified=True))


def make_ambassador():
    return services.grant_ambassador(make_admin(), UserFactory(verified=True))


# (lat, lng) de la boutique des tests, et donc la position d'un ambassadeur sur place.
SHOP_POSITION = (9.5092, -13.7122)


def make_shop(**kwargs):
    """Vitrine « numéro vérifié », complète, géolocalisée, prête à être activée."""
    kwargs.setdefault("location", Point(SHOP_POSITION[1], SHOP_POSITION[0], srid=4326))
    shop = ShopFactory(quartier=QuartierFactory(), **kwargs)
    shop.trades.add(TradeFactory())
    ShopPhotoFactory(shop=shop)
    shop.transition_to(shop.Status.PHONE_VERIFIED)
    return shop


def activate(shop):
    return shop_services.activate_shop(shop.owner, shop)


def refer(ambassador, shop):
    return services.attach_referral(shop.owner, ambassador.code, client_ip="10.0.0.1")
