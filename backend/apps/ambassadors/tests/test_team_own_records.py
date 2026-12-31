"""Un ambassadeur devenu membre de l'équipe n'agit ni sur son code ni sur sa commission
(BE-067)."""

import pytest
from django.urls import reverse

from apps.accounts import team_services
from apps.accounts.models import User
from apps.ambassadors import services
from apps.ambassadors.errors import OwnRecordError
from apps.ambassadors.models import AmbassadorProfile, Commission, CommissionRate
from apps.core.models import AuditEntry

from .factories import (
    SHOP_POSITION,
    activate,
    make_admin,
    make_ambassador,
    make_shop,
    refer,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def promoted():
    """(ambassadeur devenu administrateur, sa commission due, sans montant)."""
    profile = make_ambassador()
    shop = make_shop()
    refer(profile, shop)
    activate(shop)
    services.record_field_visit(profile.user, shop.pk, location=SHOP_POSITION)
    team_services.set_team_role(
        make_admin(), profile.user_id, User.Role.ADMIN, reason="Recrutement."
    )
    profile.user.refresh_from_db()
    return profile, Commission.objects.get()


def acts(profile, commission):
    actor = profile.user
    return [
        lambda: services.price_commission(actor, commission.pk),
        lambda: services.mark_commission_paid(actor, commission.pk),
        lambda: services.cancel_commission(actor, commission.pk),
        lambda: services.set_ambassador_active(actor, profile.pk, False),
        lambda: services.set_ambassador_active(actor, profile.pk, True),
    ]


def test_his_own_commission_and_code_are_refused(promoted):
    profile, commission = promoted
    services.create_commission_rate(make_admin(), amount=50_000, effective_from=None)
    before = AuditEntry.objects.count()

    for act in acts(profile, commission):
        with pytest.raises(OwnRecordError):
            act()

    commission.refresh_from_db()
    profile.refresh_from_db()
    assert (commission.status, commission.amount, profile.is_active) == ("due", None, True)
    assert AuditEntry.objects.count() == before


def test_another_administrator_acts(promoted):
    profile, commission = promoted
    other = make_admin()
    services.create_commission_rate(other, amount=50_000, effective_from=None)

    services.price_commission(other, commission.pk)
    services.mark_commission_paid(other, commission.pk)
    services.set_ambassador_active(other, profile.pk, False)

    commission.refresh_from_db()
    assert (commission.status, commission.amount) == ("paid", 50_000)


@pytest.mark.parametrize(
    ("model", "action"),
    [("commission", "set_amount"), ("commission", "cancel"), ("ambassadorprofile", "disable")],
)
def test_the_django_admin_applies_the_same_rule(client, promoted, model, action):
    profile, commission = promoted
    User.objects.filter(pk=profile.user_id).update(is_superuser=True)
    client.force_login(User.objects.get(pk=profile.user_id))
    target = commission if model == "commission" else profile
    url = reverse(f"admin:ambassadors_{model}_changelist")

    response = client.post(url, {"action": action, "_selected_action": [target.pk]}, follow=True)

    assert "votre propre" in response.content.decode()
    commission.refresh_from_db()
    profile.refresh_from_db()
    assert (commission.status, profile.is_active) == ("due", True)


@pytest.mark.parametrize("enabled", [True, False])
def test_an_administrator_with_a_profile_cannot_add_a_rate(promoted, enabled):
    """Le barème fixe le montant de sa propre commission (revue QA M1)."""
    profile, _ = promoted
    AmbassadorProfile.objects.filter(pk=profile.pk).update(is_active=enabled)
    before = AuditEntry.objects.count()

    with pytest.raises(OwnRecordError):
        services.create_commission_rate(profile.user, amount=900_000, effective_from=None)

    assert not CommissionRate.objects.exists()
    assert AuditEntry.objects.count() == before


def test_nor_through_the_django_admin(client, promoted):
    profile, _ = promoted
    User.objects.filter(pk=profile.user_id).update(is_superuser=True)
    client.force_login(User.objects.get(pk=profile.user_id))
    url = reverse("admin:ambassadors_commissionrate_add")

    data = {"amount": 900_000, "effective_from_0": "2027-01-01", "effective_from_1": "10:00:00"}
    response = client.post(url, data)

    assert response.status_code == 403
    assert not CommissionRate.objects.exists()
