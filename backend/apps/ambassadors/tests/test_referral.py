"""Profil d'ambassadeur et rattachement d'une vitrine (F-03)."""

import pytest
import redis
from django.db import IntegrityError, transaction

from apps.accounts.models import User
from apps.accounts.tests.factories import ProUserFactory, UserFactory
from apps.ambassadors import services
from apps.ambassadors.errors import (
    AdminRequiredError,
    AlreadyReferredError,
    AmbassadorIneligibleError,
    InvalidAmbassadorCodeError,
    ReferralTooLateError,
    SelfReferralError,
    ShopRequiredError,
)
from apps.ambassadors.models import Registration
from apps.core.exceptions import DomainError, RateLimitedError
from apps.shops import services as shop_services

from .factories import activate, make_admin, make_ambassador, make_shop, refer

pytestmark = pytest.mark.django_db

URL = "/api/v1/ambassadors/referral/"
IP = "10.0.0.1"


def test_admin_grants_a_profile_with_a_readable_code():
    user = UserFactory(verified=True)
    profile = services.grant_ambassador(make_admin(), user)
    user.refresh_from_db()
    assert user.role == User.Role.AMBASSADOR
    assert profile.is_active
    assert len(profile.code) == 6
    assert set(profile.code) <= set("23456789ABCDEFGHJKMNPQRSTUVWXYZ")


def test_granting_twice_returns_the_same_profile():
    admin, user = make_admin(), UserFactory(verified=True)
    first = services.grant_ambassador(admin, user)
    assert services.grant_ambassador(admin, user).pk == first.pk


@pytest.mark.parametrize("role", [User.Role.CLIENT, User.Role.MODERATOR, User.Role.PRO])
def test_only_an_administrator_grants_a_profile(role):
    with pytest.raises(DomainError) as error:
        services.grant_ambassador(UserFactory(role=role), UserFactory(verified=True))
    assert error.value.code == "permission_denied"


@pytest.mark.parametrize("role", [User.Role.PRO, User.Role.MODERATOR, User.Role.ADMIN])
def test_professionals_and_staff_cannot_become_ambassadors(role):
    with pytest.raises(AmbassadorIneligibleError):
        services.grant_ambassador(make_admin(), UserFactory(role=role, verified=True))


def test_attach_links_the_shop_once():
    ambassador, shop = make_ambassador(), make_shop()
    registration, created = refer(ambassador, shop)
    assert created
    assert (registration.shop_id, registration.ambassador_id) == (shop.pk, ambassador.pk)
    again, created = refer(ambassador, shop)
    assert not created
    assert again.pk == registration.pk


def test_the_code_is_read_without_case_spaces_or_dashes():
    ambassador, shop = make_ambassador(), make_shop()
    typed = f" {ambassador.code[:3].lower()}-{ambassador.code[3:].lower()} "
    services.attach_referral(shop.owner, typed, client_ip=IP)
    assert Registration.objects.get().ambassador_id == ambassador.pk


def test_a_second_ambassador_is_refused_and_the_database_guarantees_it():
    shop = make_shop()
    refer(make_ambassador(), shop)
    other = make_ambassador()
    with pytest.raises(AlreadyReferredError):
        refer(other, shop)
    with pytest.raises(IntegrityError), transaction.atomic():
        Registration.objects.create(ambassador=other, shop_id=shop.pk)


@pytest.mark.parametrize("code", ["ZZZZZZ", "", "x" * 40])
def test_unknown_code_is_refused(code):
    with pytest.raises(InvalidAmbassadorCodeError):
        services.attach_referral(make_shop().owner, code, client_ip=IP)


def test_disabled_code_is_refused_then_accepted_again():
    admin, ambassador, shop = make_admin(), make_ambassador(), make_shop()
    services.set_ambassador_active(admin, ambassador.pk, False)
    with pytest.raises(InvalidAmbassadorCodeError):
        refer(ambassador, shop)
    services.set_ambassador_active(admin, ambassador.pk, True)
    assert refer(ambassador, shop)[1]


def test_suspended_account_code_is_refused():
    ambassador = make_ambassador()
    User.objects.filter(pk=ambassador.user_id).update(is_active=False)
    with pytest.raises(InvalidAmbassadorCodeError):
        refer(ambassador, make_shop())


def test_no_self_referral():
    ambassador = make_ambassador()
    User.objects.filter(pk=ambassador.user_id).update(role=User.Role.PRO)
    ambassador.user.refresh_from_db()
    with pytest.raises(SelfReferralError):
        refer(ambassador, make_shop(owner=ambassador.user))


@pytest.mark.parametrize("then", ["active", "suspended", "closed"])
def test_no_referral_after_activation_or_closure(then):
    shop = make_shop()
    if then == "closed":
        shop.transition_to("closed")
    else:
        activate(shop)
        if then == "suspended":
            shop_services.suspend_shop(shop.pk)
    with pytest.raises(ReferralTooLateError):
        refer(make_ambassador(), shop)
    assert not Registration.objects.exists()


def test_a_shop_is_required():
    ambassador = make_ambassador()
    with pytest.raises(ShopRequiredError):
        services.attach_referral(ProUserFactory(), ambassador.code, client_ip=IP)


def test_attempts_are_limited(settings):
    settings.AMBASSADOR_CODE_LIMIT = 2
    owner = make_shop().owner
    for _ in range(2):
        with pytest.raises(InvalidAmbassadorCodeError):
            services.attach_referral(owner, "ZZZZZZ", client_ip=IP)
    with pytest.raises(RateLimitedError):
        services.attach_referral(owner, "ZZZZZZ", client_ip=IP)


def test_api_attach_returns_201_then_200_and_reveals_nothing_about_the_ambassador(api_client):
    ambassador, shop = make_ambassador(), make_shop()
    api_client.force_authenticate(shop.owner)
    first = api_client.post(URL, {"code": ambassador.code}, format="json")
    assert first.status_code == 201
    assert set(first.json()) == {"code", "attached_at"}
    assert api_client.post(URL, {"code": ambassador.code}, format="json").status_code == 200


def test_api_errors(api_client):
    assert api_client.post(URL, {"code": "ZZZZZZ"}, format="json").status_code == 401
    api_client.force_authenticate(UserFactory())
    response = api_client.post(URL, {"code": "ZZZZZZ"}, format="json")
    assert (response.status_code, response.json()["code"]) == (403, "not_professional")
    api_client.force_authenticate(make_shop().owner)
    response = api_client.post(URL, {"code": "ZZZZZZ"}, format="json")
    assert (response.status_code, response.json()["code"]) == (400, "invalid_ambassador_code")
    assert api_client.post(URL, {"code": "A", "shop": 1}, format="json").status_code == 400


def test_valid_codes_do_not_use_up_the_quota_of_a_shared_address(settings):
    settings.AMBASSADOR_CODE_LIMIT = 2
    ambassador = make_ambassador()

    for _ in range(4):
        shop = make_shop()
        assert refer(ambassador, shop)[1]
        assert not refer(ambassador, shop)[1]

    for _ in range(2):
        with pytest.raises(InvalidAmbassadorCodeError):
            services.attach_referral(make_shop().owner, "ZZZZZZ", client_ip="10.0.0.1")
    with pytest.raises(RateLimitedError):
        refer(ambassador, make_shop())


def test_without_redis_a_valid_code_is_still_accepted(monkeypatch):
    def down(*args, **kwargs):
        raise redis.ConnectionError("down")

    monkeypatch.setattr(services, "hit", down)

    assert refer(make_ambassador(), make_shop())[1]


@pytest.mark.parametrize("operation", ["price", "enable"])
def test_only_an_administrator_prices_or_enables(operation):
    moderator, ambassador = UserFactory(role=User.Role.MODERATOR), make_ambassador()

    with pytest.raises(AdminRequiredError):
        if operation == "price":
            services.price_commission(moderator, 1)
        else:
            services.set_ambassador_active(moderator, ambassador.pk, False)

    ambassador.refresh_from_db()
    assert ambassador.is_active
