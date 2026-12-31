"""Ambassadeur devenu membre de l'équipe : sur SA propre inscription, il reste un ambassadeur.
Il ne lève pas un retrait de badge, ne le remet pas et n'ouvre pas sa commission ainsi."""

from datetime import timedelta

import pytest
from django.contrib.auth.models import Permission
from django.urls import reverse
from django.utils import timezone
from freezegun import freeze_time

from apps.accounts.models import User
from apps.ambassadors import services
from apps.ambassadors.models import Commission, CommissionRate, FieldVisit
from apps.core.exceptions import DomainError
from apps.shops import services as shop_services

from .factories import SHOP_POSITION, activate, make_admin, make_ambassador, make_shop, refer

pytestmark = pytest.mark.django_db

FAR = (10.5, -12.0)


@pytest.fixture
def signup():
    """Visite prouvée puis ambassadeur passé modérateur ; vitrine pas encore active."""
    CommissionRate.objects.create(amount=1000, effective_from=timezone.now() - timedelta(days=1))
    ambassador, shop = make_ambassador(), make_shop()
    registration, _ = refer(ambassador, shop)
    user = ambassador.user
    services.record_field_visit(user, shop.pk, location=SHOP_POSITION)
    user.role, user.is_staff = User.Role.MODERATOR, True
    user.save(update_fields=["role", "is_staff"])
    user.user_permissions.set(Permission.objects.filter(content_type__app_label="ambassadors"))
    return user, shop, registration


@pytest.fixture
def revoked(signup):
    """Badge retiré par l'équipe, puis vitrine activée : aucune commission."""
    user, shop, registration = signup
    services.revoke_field_verification(make_admin(), shop.pk)
    activate(shop)
    services.record_activation(shop.pk)
    return user, shop, registration


def assert_still_revoked(shop, registration) -> None:
    shop.refresh_from_db()
    registration.refresh_from_db()
    assert shop.field_verified_at is None
    assert registration.badge_revoked_at is not None
    assert not Commission.objects.exists()


def api_visit(api_client, user, registration, position):
    api_client.force_authenticate(user)
    url = f"/api/v1/ambassadors/me/registrations/{registration.pk}/visits/"
    payload = {"location": {"lat": position[0], "lng": position[1]}}
    return api_client.post(url, payload, format="json")


def test_replaying_from_the_admin_does_not_restore_the_badge(revoked, client):
    user, shop, registration = revoked
    client.force_login(user)

    response = client.post(
        reverse("admin:ambassadors_registration_changelist"),
        {"action": "verify", "_selected_action": [registration.pk]},
        follow=True,
    )

    assert response.status_code == 200
    assert "1 ligne(s) traitée(s)" in response.content.decode()  # rejeu sans effet
    assert_still_revoked(shop, registration)


def test_replaying_from_far_through_the_api_does_not_restore_the_badge(revoked, api_client):
    user, shop, registration = revoked

    assert api_visit(api_client, user, registration, FAR).status_code == 200

    assert_still_revoked(shop, registration)


def test_a_new_near_visit_another_day_does_not_restore_the_badge(revoked, api_client):
    user, shop, registration = revoked

    with freeze_time(timezone.now() + timedelta(days=1)):
        assert api_visit(api_client, user, registration, SHOP_POSITION).status_code == 201

    assert FieldVisit.objects.count() == 2  # tracée, sans badge
    assert_still_revoked(shop, registration)


def test_a_replay_does_not_put_back_a_badge_lost_in_a_move(signup):
    user, shop, _ = signup
    shop_services.update_shop(shop.owner, shop, location=FAR)

    services.record_field_visit(user, shop.pk)

    shop.refresh_from_db()
    assert shop.field_verified_at is None


def test_a_disabled_code_is_not_bypassed_on_their_own_registration(signup):
    user, shop, _ = signup
    services.set_ambassador_active(make_admin(), user.ambassador_profile.pk, False)

    with freeze_time(timezone.now() + timedelta(days=1)), pytest.raises(DomainError) as error:
        services.record_field_visit(user, shop.pk, location=SHOP_POSITION)

    assert error.value.code == "ambassador_inactive"


def test_another_team_member_still_restores_the_badge(revoked):
    _, shop, registration = revoked

    services.record_field_visit(make_admin(), shop.pk)

    shop.refresh_from_db()
    registration.refresh_from_db()
    assert shop.field_verified_at is not None
    assert registration.badge_revoked_at is None
    assert Commission.objects.count() == 1


def test_on_someone_elses_registration_they_act_as_the_team(signup):
    user, _, _ = signup
    other = make_shop()
    refer(make_ambassador(), other)
    services.revoke_field_verification(make_admin(), other.pk)

    services.record_field_visit(user, other.pk)

    other.refresh_from_db()
    assert other.field_verified_at is not None
