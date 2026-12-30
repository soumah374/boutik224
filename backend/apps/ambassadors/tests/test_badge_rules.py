"""Badge « vérifié terrain » : une visite enregistrée, un lieu, et le dernier mot à l'équipe."""

from datetime import timedelta

import pytest
from django.utils import timezone
from freezegun import freeze_time

from apps.ambassadors import services
from apps.ambassadors.errors import VisitedShopPlaceMissingError
from apps.ambassadors.models import FieldVisit
from apps.referentials.tests.factories import QuartierFactory
from apps.shops import services as shop_services

from .factories import make_admin, make_ambassador, make_shop, refer

pytestmark = pytest.mark.django_db

PLACE = (9.5, -13.7)
FAR = (10.5, -12.0)


@pytest.fixture
def signup():
    ambassador, shop = make_ambassador(), make_shop()
    refer(ambassador, shop)
    return ambassador.user, shop


def verified(shop) -> bool:
    shop.refresh_from_db()
    return shop.field_verified_at is not None


def move(shop, **change) -> None:
    shop_services.update_shop(shop.owner, shop, **change)


def test_replaying_the_visit_does_not_undo_a_removal(signup):
    ambassador, shop = signup
    services.record_field_visit(ambassador, shop.pk)
    services.revoke_field_verification(make_admin(), shop.pk)

    _, created = services.record_field_visit(ambassador, shop.pk)

    assert not created
    assert not verified(shop)


def test_the_ambassador_never_undoes_a_removal_only_the_staff_does(signup):
    ambassador, shop = signup
    services.record_field_visit(ambassador, shop.pk)
    services.revoke_field_verification(make_admin(), shop.pk)
    with freeze_time(timezone.now() + timedelta(days=2)):
        assert services.record_field_visit(ambassador, shop.pk)[1]  # visite tracée, sans badge
        assert not verified(shop)

        services.record_field_visit(make_admin(), shop.pk)
        assert verified(shop)
        move(shop, quartier=QuartierFactory())
    with freeze_time(timezone.now() + timedelta(days=4)):  # retrait levé par l'équipe
        services.record_field_visit(ambassador, shop.pk)
        assert verified(shop)


def test_the_staff_puts_back_a_badge_removed_by_mistake_the_same_day(signup):
    _, shop = signup
    admin = make_admin()
    services.record_field_visit(admin, shop.pk)
    services.revoke_field_verification(admin, shop.pk)

    services.record_field_visit(admin, shop.pk)

    assert verified(shop)


def test_after_a_move_only_a_new_recorded_visit_gives_the_badge_back(signup):
    ambassador, shop = signup
    move(shop, location=PLACE)
    services.record_field_visit(ambassador, shop.pk, location=PLACE)
    move(shop, location=FAR)

    services.record_field_visit(ambassador, shop.pk)
    assert not verified(shop)

    with freeze_time(timezone.now() + timedelta(days=1)):
        services.record_field_visit(ambassador, shop.pk)
    assert verified(shop)
    assert FieldVisit.objects.count() == 2


def test_small_steps_end_up_losing_the_badge(signup):
    ambassador, shop = signup
    move(shop, location=PLACE)
    services.record_field_visit(ambassador, shop.pk)

    move(shop, location=(PLACE[0] + 0.0009, PLACE[1]))
    assert verified(shop)  # moins de 100 m environ : position précisée
    move(shop, location=(PLACE[0] + 0.0018, PLACE[1]))
    assert not verified(shop)


@pytest.mark.parametrize(("position", "kept"), [((9.5005, -13.7), True), (FAR, False)])
def test_a_first_position_is_compared_with_the_place_of_the_visit(signup, position, kept):
    ambassador, shop = signup
    services.record_field_visit(ambassador, shop.pk, location=PLACE)

    move(shop, location=None)
    assert verified(shop)  # rien n'a changé
    move(shop, location=position)

    assert verified(shop) is kept


def test_a_first_position_becomes_the_reference_when_the_visit_had_none(signup):
    ambassador, shop = signup
    services.record_field_visit(ambassador, shop.pk)

    move(shop, location=PLACE)
    assert verified(shop)
    move(shop, location=FAR)
    assert not verified(shop)


def test_removing_the_position_or_changing_the_quartier_loses_the_badge(signup):
    ambassador, shop = signup
    move(shop, location=PLACE)
    services.record_field_visit(ambassador, shop.pk)
    move(shop, quartier=shop.quartier)
    assert verified(shop)
    move(shop, location=None)
    assert not verified(shop)

    services.record_field_visit(make_admin(), shop.pk)
    assert verified(shop)
    move(shop, quartier=QuartierFactory())
    assert not verified(shop)


def test_a_shop_without_quartier_cannot_be_verified(signup):
    ambassador, shop = signup
    move(shop, quartier=None)

    with pytest.raises(VisitedShopPlaceMissingError):
        services.record_field_visit(ambassador, shop.pk)

    assert not FieldVisit.objects.exists()
    assert not verified(shop)


def test_the_first_date_of_the_badge_is_kept(signup):
    ambassador, shop = signup
    services.record_field_visit(ambassador, shop.pk)
    shop.refresh_from_db()
    first = shop.field_verified_at

    with freeze_time(timezone.now() + timedelta(days=3)):
        services.record_field_visit(ambassador, shop.pk)

    shop.refresh_from_db()
    assert shop.field_verified_at == first


def test_the_place_of_the_visit_is_erased_with_the_account_and_never_published(signup, api_client):
    ambassador, shop = signup
    services.record_field_visit(ambassador, shop.pk, location=PLACE)
    shop.refresh_from_db()
    assert shop.field_verified_location is not None
    shop_services.activate_shop(shop.owner, shop)
    body = api_client.get(f"/api/v1/shops/{shop.pk}/")
    assert "field_verified_location" not in body.json()
    assert "9.5" not in body.content.decode()

    from apps.accounts import services as account_services

    account_services.anonymize_account(shop.owner)

    shop.refresh_from_db()
    assert shop.field_verified_location is None
