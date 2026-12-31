"""BE-068 : un client devient professionnel en créant sa vitrine."""

from typing import cast

import pytest
import redis

from apps.accounts import team_services
from apps.accounts.errors import AccountDisabledError
from apps.accounts.models import Device, User
from apps.accounts.tests.factories import UserFactory
from apps.ambassadors.models import Registration
from apps.ambassadors.tests.factories import make_ambassador
from apps.core.models import AuditEntry, OutboxEvent
from apps.shops import services
from apps.shops.errors import (
    AccountDeletedError,
    NotProfessionalError,
    ShortCodeUnavailableError,
)
from apps.shops.models import Shop

from .helpers import SHOPS_URL, client_for, make_pro, make_refs, shop_url, valid_payload

pytestmark = pytest.mark.django_db


@pytest.fixture
def refs():
    return make_refs()


def make_client(**kwargs) -> User:
    return cast(User, UserFactory(verified=True, **kwargs))


def administrator() -> User:
    return cast(User, UserFactory(role=User.Role.ADMIN, is_staff=True, verified=True))


def post(user, refs, **overrides):
    return client_for(user).post(SHOPS_URL, valid_payload(refs, **overrides), format="json")


def role_of(user) -> str:
    return User.objects.get(pk=user.pk).role


def promotions(user):
    return AuditEntry.objects.filter(action="account.became_pro", target_id=user.pk)


def untouched(user, role=User.Role.CLIENT):
    assert role_of(user) == role
    assert not Shop.objects.exists()
    assert not promotions(user).exists()


# ------------------------------------------------------------------ passage en professionnel
def test_a_client_becomes_professional_by_creating_a_shop(refs):
    user = make_client()
    device = Device.objects.create(user=user, device_id="0b6f3c1e-8a52-4d0a-9c1b-2f7e5a4d9c11")

    response = post(user, refs)

    assert response.status_code == 201, response.content
    assert response.json()["status"] == "phone_verified"
    assert role_of(user) == User.Role.PRO
    device.refresh_from_db()
    assert device.revoked_at is None
    entry = promotions(user).get()
    assert (entry.actor_id, entry.target_type) == (user.pk, "account")
    assert (entry.details, entry.reason) == ({"from": "client", "to": "pro"}, "")
    assert entry.created_at is not None


def test_an_unverified_client_becomes_professional_with_a_registered_shop():
    user = UserFactory()
    shop = services.create_shop(user, name="Atelier")
    assert (role_of(user), shop.status) == (User.Role.PRO, Shop.Status.REGISTERED)


def test_a_professional_creating_a_shop_leaves_no_role_trace(refs):
    user = make_pro()
    assert post(user, refs).status_code == 201
    assert not promotions(user).exists()


@pytest.mark.parametrize(
    ("fields", "reason"),
    [
        ({"role": User.Role.AMBASSADOR}, "ambassador"),
        ({"role": User.Role.MODERATOR, "is_staff": True}, "team"),
        ({"role": User.Role.ADMIN, "is_staff": True}, "team"),
        ({"role": User.Role.ADMIN, "is_staff": True, "is_superuser": True}, "team"),
        ({"role": User.Role.CLIENT, "is_staff": True}, "team"),
        ({"role": User.Role.PRO, "is_staff": True}, "team"),
    ],
)
def test_the_team_and_ambassadors_are_refused(refs, fields, reason):
    user = make_client(**fields)

    response = post(user, refs)

    assert response.status_code == 403, response.content
    assert response.json()["code"] == "not_professional"
    assert response.json()["details"] == {"reason": reason}
    untouched(user, fields["role"])


@pytest.mark.parametrize("role", [User.Role.CLIENT, User.Role.PRO])
def test_a_suspended_account_is_refused_even_with_a_stale_instance(role):
    user = make_client(role=role)
    User.objects.filter(pk=user.pk).update(is_active=False)

    with pytest.raises(AccountDisabledError):
        services.create_shop(user, name="Atelier")

    untouched(user, role)


def test_a_deleted_account_is_refused():
    user = make_client()
    User.objects.filter(pk=user.pk).update(anonymized_at="2026-01-01T00:00:00Z")

    with pytest.raises(AccountDeletedError):
        services.create_shop(user, name="Atelier")

    untouched(user)


@pytest.mark.parametrize("role", [User.Role.AMBASSADOR, User.Role.MODERATOR])
def test_the_role_is_read_from_the_database_not_from_the_session(role):
    stale = make_client()
    User.objects.filter(pk=stale.pk).update(role=role, is_staff=role in User.STAFF_ROLES)

    with pytest.raises(NotProfessionalError):
        services.create_shop(stale, name="Atelier")

    untouched(stale, role)


# ------------------------------------------------------------------ échecs : il reste client
def test_a_validation_error_leaves_the_account_client(refs):
    user = make_client()
    response = post(user, refs, name="")
    assert response.status_code == 400
    untouched(user)


def test_a_failure_after_the_insertion_leaves_the_account_client(monkeypatch):
    user = make_client()

    def boom(*args, **kwargs):
        raise RuntimeError("panne")

    monkeypatch.setattr(services, "publish_event", boom)
    with pytest.raises(RuntimeError):
        services.create_shop(user, name="Atelier")

    untouched(user)
    assert not OutboxEvent.objects.exists()


def test_no_free_short_code_leaves_the_account_client(monkeypatch, refs):
    def no_code(*args, **kwargs):
        raise ShortCodeUnavailableError()

    monkeypatch.setattr(services, "_insert_shop", no_code)
    user = make_client()

    response = post(user, refs)

    assert response.status_code == 503, response.content
    untouched(user)


def test_a_client_who_already_has_a_shop_is_refused_and_stays_client(refs):
    """Compte remis en client sans trace (avant BE-067) : il ne reprend pas ses droits."""
    user = make_pro()
    assert post(user, refs).status_code == 201
    User.objects.filter(pk=user.pk).update(role=User.Role.CLIENT)

    response = post(user, refs)

    assert response.status_code == 409
    assert response.json()["code"] == "shop_exists"
    assert role_of(user) == User.Role.CLIENT
    assert not promotions(user).exists()


def test_a_second_creation_is_refused(refs):
    user = make_client()
    assert post(user, refs).status_code == 201

    response = post(user, refs)

    assert (response.status_code, response.json()["code"]) == (409, "shop_exists")
    assert promotions(user).count() == 1


# ------------------------------------------------------------------ remise en client
def demote(user, role=User.Role.CLIENT):
    return team_services.set_public_role(administrator(), user.pk, role, reason="Abus")


def test_an_account_set_back_to_client_by_an_administrator_cannot_return_by_itself(refs):
    user = make_pro()
    demote(user)

    response = post(user, refs)

    assert response.status_code == 403
    assert response.json()["details"] == {"reason": "removed_by_admin"}
    untouched(user)


def test_the_administrator_can_give_the_professional_role_back(refs):
    user = make_pro()
    demote(user)
    demote(user, User.Role.PRO)

    assert post(user, refs).status_code == 201


def test_an_ambassador_set_to_client_by_an_administrator_may_create_a_shop(refs):
    user = make_client(role=User.Role.AMBASSADOR)
    demote(user)

    assert post(user, refs).status_code == 201
    assert role_of(user) == User.Role.PRO


def test_after_a_demotion_the_shop_stays_public_and_the_role_is_not_recovered(refs):
    user = make_client()
    services.create_shop(user, name="Atelier")
    Shop.objects.filter(owner=user).update(status=Shop.Status.ACTIVE)
    shop = Shop.objects.get()
    demote(user)

    again = post(user, refs)
    public = client_for(None).get(shop_url(shop.pk))

    assert (again.status_code, again.json()["details"]) == (403, {"reason": "removed_by_admin"})
    assert public.status_code == 200
    assert role_of(user) == User.Role.CLIENT


def test_the_last_choice_of_the_administrator_is_the_one_that_counts(refs):
    """Ambassadeur remis en client, rendu pro, puis remis en client : refusé."""
    user = make_client(role=User.Role.AMBASSADOR)
    demote(user)
    demote(user, User.Role.PRO)
    demote(user)

    response = post(user, refs)

    assert response.json()["details"] == {"reason": "removed_by_admin"}
    untouched(user)


def test_a_client_with_an_old_ambassador_profile_may_create_but_not_use_his_own_code(refs):
    ambassador = make_ambassador()
    user = ambassador.user
    demote(user)

    assert post(User.objects.get(pk=user.pk), refs).status_code == 201
    response = client_for(User.objects.get(pk=user.pk)).post(
        "/api/v1/ambassadors/referral/", {"code": ambassador.code}, format="json"
    )

    assert (response.status_code, response.json()["code"]) == (409, "self_referral")
    assert not Registration.objects.exists()


# ------------------------------------------------------------------ limite de débit
def test_creations_are_limited_per_person(refs, settings):
    settings.SHOP_CREATE_LIMIT = 2
    user = make_client()
    assert post(user, refs).status_code == 201
    assert post(user, refs).status_code == 409

    response = post(user, refs)

    assert response.status_code == 429
    assert response.json()["code"] == "rate_limited"
    assert 0 < int(response["Retry-After"]) <= settings.SHOP_CREATE_WINDOW_SECONDS
    other = make_client()
    assert post(other, refs).status_code == 201


def test_a_throttled_client_stays_client(refs, settings):
    settings.SHOP_CREATE_LIMIT = 1
    user = make_client(role=User.Role.AMBASSADOR)
    assert post(user, refs).status_code == 403
    User.objects.filter(pk=user.pk).update(role=User.Role.CLIENT)

    assert post(user, refs).status_code == 429
    untouched(user)


def test_the_limit_is_open_when_redis_is_down(monkeypatch, refs):
    def down(*args, **kwargs):
        raise redis.ConnectionError

    monkeypatch.setattr(services, "hit", down)

    assert post(make_client(), refs).status_code == 201
