"""Factories des ambassadeurs. Le rattachement passe par les services, comme en production."""

from typing import cast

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


def make_shop(**kwargs):
    """Vitrine « numéro vérifié », complète, prête à être activée."""
    shop = ShopFactory(quartier=QuartierFactory(), **kwargs)
    shop.trades.add(TradeFactory())
    ShopPhotoFactory(shop=shop)
    shop.transition_to(shop.Status.PHONE_VERIFIED)
    return shop


def activate(shop):
    return shop_services.activate_shop(shop.owner, shop)


def refer(ambassador, shop):
    return services.attach_referral(shop.owner, ambassador.code, client_ip="10.0.0.1")
