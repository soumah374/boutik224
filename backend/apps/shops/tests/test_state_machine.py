"""Machine d'états de la vitrine et conditions d'activation (BE-020, F-20)."""

import itertools

import pytest

from apps.core.models import OutboxEvent
from apps.shops import services
from apps.shops.errors import (
    InvalidShopTransitionError,
    NotShopOwnerError,
    ShopIncompleteError,
)
from apps.shops.models import Shop

from .helpers import OTHER_PHONE, PHOTO_KEY, make_pro, make_refs

pytestmark = pytest.mark.django_db

S = Shop.Status

ALLOWED = {
    (S.REGISTERED, S.PHONE_VERIFIED),
    (S.REGISTERED, S.CLOSED),
    (S.PHONE_VERIFIED, S.ACTIVE),
    (S.PHONE_VERIFIED, S.CLOSED),
    (S.ACTIVE, S.SUSPENDED),
    (S.ACTIVE, S.CLOSED),
    (S.SUSPENDED, S.ACTIVE),
    (S.SUSPENDED, S.CLOSED),
}


def complete_shop(owner, refs, status=S.PHONE_VERIFIED, **kwargs) -> Shop:
    shop = services.create_shop(
        owner, name="Atelier", trades=[refs["trade"]], quartier=refs["quartier"], **kwargs
    )
    services.add_photo(owner, shop, PHOTO_KEY.format(shop_id=shop.pk))
    shop.refresh_from_db()
    if status != shop.status:
        Shop.objects.filter(pk=shop.pk).update(status=status)
        shop.refresh_from_db()
    return shop


def bare_shop(owner, status) -> Shop:
    return Shop.objects.create(owner=owner, name="X", status=status)


# ------------------------------------------------------------------ création
def test_create_starts_registered_then_phone_verified_when_owner_verified():
    refs = make_refs()
    shop = services.create_shop(make_pro(), name="Atelier", trades=[refs["trade"]])
    assert shop.status == S.PHONE_VERIFIED


def test_create_stays_registered_when_owner_phone_not_verified():
    shop = services.create_shop(make_pro(verified=False), name="Atelier")
    assert shop.status == S.REGISTERED


def test_create_publishes_event_without_personal_data():
    shop = services.create_shop(make_pro(), name="Atelier Secret")
    events = list(OutboxEvent.objects.filter(event_type="shop.created"))
    assert len(events) == 1
    assert events[0].payload == {"shop_id": shop.pk}


def test_only_professionals_can_create():
    from apps.shops.errors import NotProfessionalError

    with pytest.raises(NotProfessionalError):
        services.create_shop(make_pro(role="client"), name="Atelier")


def test_one_shop_per_owner():
    from apps.shops.errors import ShopAlreadyExistsError

    owner = make_pro()
    services.create_shop(owner, name="Atelier")
    with pytest.raises(ShopAlreadyExistsError):
        services.create_shop(owner, name="Autre")


# ------------------------------------------------------------------ activation
def test_activation_succeeds_when_complete():
    refs = make_refs()
    owner = make_pro()
    shop = complete_shop(owner, refs)
    services.activate_shop(owner, shop)
    shop.refresh_from_db()
    assert shop.status == S.ACTIVE
    assert shop.activated_at is not None
    assert OutboxEvent.objects.filter(event_type="shop.status_changed").exists()


@pytest.mark.parametrize("missing", ["name", "trades", "quartier", "photo"])
def test_activation_refused_when_a_required_item_is_missing(missing):
    refs = make_refs()
    owner = make_pro()
    shop = complete_shop(owner, refs)
    if missing == "name":
        Shop.objects.filter(pk=shop.pk).update(name="")
    elif missing == "trades":
        shop.trades.clear()
    elif missing == "quartier":
        Shop.objects.filter(pk=shop.pk).update(quartier=None)
    else:
        shop.photos.all().delete()
    shop = Shop.objects.get(pk=shop.pk)
    with pytest.raises(ShopIncompleteError) as exc:
        services.activate_shop(owner, shop)
    assert exc.value.details["missing"] == [missing]
    shop.refresh_from_db()
    assert shop.status == S.PHONE_VERIFIED


def test_activation_reports_all_missing_items():
    owner = make_pro()
    shop = services.create_shop(owner, name="Atelier")
    with pytest.raises(ShopIncompleteError) as exc:
        services.activate_shop(owner, shop)
    assert exc.value.details["missing"] == ["trades", "quartier", "photo"]


def test_activation_refused_for_other_user():
    refs = make_refs()
    owner = make_pro()
    shop = complete_shop(owner, refs)
    with pytest.raises(NotShopOwnerError):
        services.activate_shop(make_pro(OTHER_PHONE), shop)
    shop.refresh_from_db()
    assert shop.status == S.PHONE_VERIFIED


def test_registered_cannot_jump_to_active_even_when_complete():
    refs = make_refs()
    owner = make_pro(verified=False)
    shop = complete_shop(owner, refs, status=S.REGISTERED)
    with pytest.raises(InvalidShopTransitionError):
        services.activate_shop(owner, shop)
    shop.refresh_from_db()
    assert shop.status == S.REGISTERED


def test_registered_to_phone_verified_requires_verified_owner_phone():
    owner = make_pro(verified=False)
    shop = bare_shop(owner, S.REGISTERED)
    with pytest.raises(InvalidShopTransitionError):
        shop.transition_to(S.PHONE_VERIFIED)
    owner.mark_phone_verified()
    shop.refresh_from_db()
    shop.transition_to(S.PHONE_VERIFIED)
    assert shop.status == S.PHONE_VERIFIED


# ------------------------------------------------------------------ transitions
@pytest.mark.parametrize(
    ("source", "target"),
    [(a, b) for a, b in itertools.product(S, S) if (a, b) not in ALLOWED],
)
def test_forbidden_transitions_are_refused(source, target):
    owner = make_pro()
    shop = bare_shop(owner, source)
    with pytest.raises(InvalidShopTransitionError):
        shop.transition_to(target)
    shop.refresh_from_db()
    assert shop.status == source


@pytest.mark.parametrize(
    ("source", "target"),
    [t for t in ALLOWED if t[1] != S.ACTIVE],
)
def test_allowed_transitions_are_applied(source, target):
    owner = make_pro()
    shop = bare_shop(owner, source)
    shop.transition_to(target)
    shop.refresh_from_db()
    assert shop.status == target


@pytest.mark.parametrize("source", [S.PHONE_VERIFIED, S.SUSPENDED])
def test_allowed_transition_to_active_applies_when_complete(source):
    refs = make_refs()
    owner = make_pro()
    shop = complete_shop(owner, refs, status=source)
    shop.transition_to(S.ACTIVE)
    shop.refresh_from_db()
    assert shop.status == S.ACTIVE


def test_closed_is_terminal_and_not_editable():
    owner = make_pro()
    shop = bare_shop(owner, S.CLOSED)
    with pytest.raises(InvalidShopTransitionError):
        services.update_shop(owner, shop, name="Nouveau")


def test_suspend_and_reinstate_services():
    refs = make_refs()
    owner = make_pro()
    shop = complete_shop(owner, refs, status=S.ACTIVE)
    services.suspend_shop(shop.pk)
    shop.refresh_from_db()
    assert shop.status == S.SUSPENDED
    services.reinstate_shop(shop.pk)
    shop.refresh_from_db()
    assert shop.status == S.ACTIVE


# ------------------------------------------------------------------ photos
def test_cannot_remove_last_photo_of_active_shop():
    from apps.shops.errors import ShopIncompleteError as Incomplete

    refs = make_refs()
    owner = make_pro()
    shop = complete_shop(owner, refs, status=S.ACTIVE)
    photo = shop.photos.get()
    with pytest.raises(Incomplete):
        services.remove_photo(owner, shop, photo.pk)
    assert shop.photos.count() == 1


def test_active_shop_cannot_blank_required_fields():
    refs = make_refs()
    owner = make_pro()
    shop = complete_shop(owner, refs, status=S.ACTIVE)
    with pytest.raises(ShopIncompleteError):
        services.update_shop(owner, shop, name="")
    with pytest.raises(ShopIncompleteError):
        services.update_shop(owner, shop, trades=[])
    with pytest.raises(ShopIncompleteError):
        services.update_shop(owner, shop, quartier=None)


def test_photo_limit_and_duplicates():
    from apps.shops.errors import PhotoLimitError

    owner = make_pro()
    shop = services.create_shop(owner, name="Atelier")
    for i in range(services.MAX_PHOTOS):
        services.add_photo(owner, shop, f"shops/{shop.pk}/p{i}.jpg")
    with pytest.raises(PhotoLimitError):
        services.add_photo(owner, shop, f"shops/{shop.pk}/extra.jpg")
