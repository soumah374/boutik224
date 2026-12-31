"""Suppression de compte (données effacées, pièces gardées) et back-office Django."""

import pytest
from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Permission
from django.urls import reverse
from django.utils import timezone

from apps.accounts import services as account_services
from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from apps.ambassadors import events, services
from apps.ambassadors.errors import InvalidAmbassadorCodeError
from apps.ambassadors.models import (
    AmbassadorProfile,
    Commission,
    CommissionRate,
    FieldVisit,
    Registration,
)
from apps.core.models import OutboxEvent

from .factories import SHOP_POSITION, activate, make_ambassador, make_shop, refer

pytestmark = pytest.mark.django_db


def signup():
    """Inscription complète : visite avec position, vitrine active, commission due."""
    CommissionRate.objects.create(amount=1000, effective_from=timezone.now())
    ambassador, shop = make_ambassador(), make_shop()
    refer(ambassador, shop)
    services.record_field_visit(ambassador.user, shop.pk, location=SHOP_POSITION)
    activate(shop)
    services.record_activation(shop.pk)
    return ambassador, shop


def delete_account(user) -> None:
    account_services.anonymize_account(user)
    event = OutboxEvent.objects.filter(event_type="account.anonymized").latest("id")
    for _ in range(2):  # livraison au moins une fois
        events.on_account_anonymized(str(event.pk), event.payload)


def assert_pieces_are_kept() -> None:
    assert Registration.objects.count() == Commission.objects.count() == 1
    assert FieldVisit.objects.count() == 1


def test_the_professional_leaves_no_personal_data():
    _, shop = signup()
    delete_account(shop.owner)
    shop.refresh_from_db()
    assert shop.field_verified_at is None
    assert FieldVisit.objects.get().location is None
    assert_pieces_are_kept()
    assert Commission.objects.get().status == Commission.Status.DUE


def test_the_ambassador_leaves_no_personal_data_and_the_code_dies():
    ambassador, _ = signup()
    delete_account(ambassador.user)
    ambassador.refresh_from_db()
    assert ambassador.is_active is False
    assert FieldVisit.objects.get().location is None
    assert_pieces_are_kept()
    with pytest.raises(InvalidAmbassadorCodeError):
        refer(ambassador, make_shop())


# ---------------------------------------------------------------------------- admin Django
@pytest.fixture
def staff(client):
    admin = User.objects.create_superuser("+224620000001", "x-Long-password-1")
    client.force_login(admin)
    return client


def action(client, model: str, name: str, *ids: int):
    url = reverse(f"admin:ambassadors_{model}_changelist")
    data = {"action": name, "_selected_action": list(ids)}
    return client.post(url, data, follow=True)


def test_admin_grants_disables_and_enables_a_profile(staff):
    user = UserFactory(verified=True)
    add = reverse("admin:ambassadors_ambassadorprofile_add")
    assert staff.post(add, {"user": user.pk}).status_code == 302
    profile = AmbassadorProfile.objects.get()
    assert profile.user_id == user.pk and len(profile.code) == 6
    action(staff, "ambassadorprofile", "disable", profile.pk)
    profile.refresh_from_db()
    assert not profile.is_active
    action(staff, "ambassadorprofile", "enable", profile.pk)
    profile.refresh_from_db()
    assert profile.is_active


def test_admin_refuses_an_ineligible_account_with_a_message(staff):
    add = reverse("admin:ambassadors_ambassadorprofile_add")
    response = staff.post(add, {"user": UserFactory(role=User.Role.PRO).pk})
    assert response.status_code == 200
    assert "ne peut pas devenir ambassadeur" in response.content.decode()
    assert not AmbassadorProfile.objects.exists()


def test_admin_settles_commissions_and_reports_refusals(staff):
    signup()
    commission = Commission.objects.get()
    Commission.objects.update(amount=None)
    response = action(staff, "commission", "mark_paid", commission.pk)
    assert "Aucun montant" in response.content.decode()
    action(staff, "commission", "set_amount", commission.pk)
    action(staff, "commission", "mark_paid", commission.pk)
    commission.refresh_from_db()
    assert (commission.status, commission.amount) == ("paid", 1000)
    response = action(staff, "commission", "cancel", commission.pk)
    assert "pas autorisé" in response.content.decode()


def test_admin_records_a_visit_and_revokes_the_badge(staff):
    ambassador, shop = make_ambassador(), make_shop()
    registration, _ = refer(ambassador, shop)
    action(staff, "registration", "verify", registration.pk)
    shop.refresh_from_db()
    assert shop.field_verified_at is not None
    action(staff, "registration", "revoke_verification", registration.pk)
    shop.refresh_from_db()
    assert shop.field_verified_at is None


@pytest.mark.parametrize("model", ["registration", "commission", "fieldvisit"])
def test_accounting_pieces_are_read_only(staff, model):
    signup()
    assert staff.get(reverse(f"admin:ambassadors_{model}_add")).status_code == 403
    pk = (
        {"registration": Registration, "commission": Commission, "fieldvisit": FieldVisit}[model]
        .objects.get()
        .pk
    )
    assert staff.post(reverse(f"admin:ambassadors_{model}_delete", args=[pk])).status_code == 403


def test_a_rate_is_added_but_never_rewritten(staff):
    add = reverse("admin:ambassadors_commissionrate_add")
    data = {"amount": 2500, "effective_from_0": "2027-01-01", "effective_from_1": "00:00:00"}
    assert staff.post(add, data).status_code == 302
    rate = CommissionRate.objects.get()
    change = reverse("admin:ambassadors_commissionrate_change", args=[rate.pk])
    assert staff.post(change, {**data, "amount": 9}).status_code == 403


# -------------------------------------------------------------------- droits et trace (QA)
@pytest.fixture
def moderator(client):
    user = UserFactory(role=User.Role.MODERATOR, is_staff=True, verified=True)
    user.user_permissions.set(Permission.objects.filter(content_type__app_label="ambassadors"))
    client.force_login(user)
    return client


@pytest.mark.parametrize("model", ["ambassadorprofile", "commissionrate"])
def test_a_moderator_never_grants_a_profile_nor_sets_a_rate(moderator, model):
    data = {
        "user": UserFactory(verified=True).pk,
        "amount": 9999,
        "effective_from_0": "2020-01-01",
        "effective_from_1": "00:00:00",
    }

    response = moderator.post(reverse(f"admin:ambassadors_{model}_add"), data)

    assert response.status_code == 403
    assert not AmbassadorProfile.objects.exists()
    assert not CommissionRate.objects.exists()


def test_a_moderator_settles_nothing(moderator):
    ambassador, _ = signup()
    commission = Commission.objects.get()
    for name in ("mark_paid", "cancel", "set_amount"):
        action(moderator, "commission", name, commission.pk)
    action(moderator, "ambassadorprofile", "disable", ambassador.pk)

    commission.refresh_from_db()
    ambassador.refresh_from_db()
    assert (commission.status, ambassador.is_active) == ("due", True)
    assert not LogEntry.objects.exists()


@pytest.mark.parametrize(
    ("model", "name", "trace"),
    [
        ("commission", "mark_paid", "Marquer payée"),
        ("commission", "cancel", "Annuler"),
        ("commission", "set_amount", "Poser le montant"),
        ("ambassadorprofile", "disable", "Désactiver le code"),
        ("registration", "revoke_verification", "Retirer"),
    ],
)
def test_each_action_keeps_its_author(staff, model, name, trace):
    ambassador, shop = signup()
    pk = {
        "commission": Commission.objects.get().pk,
        "ambassadorprofile": ambassador.pk,
        "registration": Registration.objects.get(shop=shop).pk,
    }[model]

    action(staff, model, name, pk)

    entry = LogEntry.objects.get()
    assert (entry.object_id, entry.user.is_superuser) == (str(pk), True)
    assert trace in entry.change_message
