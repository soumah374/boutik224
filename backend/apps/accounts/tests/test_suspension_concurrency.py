"""Verrous de la suspension (BE-067)."""

import threading
import uuid

import pytest
from django.db import transaction

from apps.accounts import services, team_services
from apps.accounts.models import Device, User
from apps.payments.tests.threads import meeting, together
from apps.shops.tests.test_realizations_concurrency import in_thread

from .factories import UserFactory
from .otp_helpers import PHONE

pytestmark = pytest.mark.django_db(transaction=True)


def admin():
    return UserFactory(role=User.Role.ADMIN, is_staff=True, verified=True)


def active_admins():
    return User.objects.filter(role=User.Role.ADMIN, is_active=True).count()


def test_two_administrators_suspending_each_other_leave_one(monkeypatch):
    first, second = admin(), admin()
    monkeypatch.setattr(
        team_services, "_lock_accounts", meeting(team_services._lock_accounts)
    )

    outcomes = together(
        lambda: team_services.suspend_account(first, second.pk, reason="x"),
        lambda: team_services.suspend_account(second, first.pk, reason="x"),
    )

    assert sorted(type(item).__name__ for item in outcomes) == ["TeamForbiddenError", "User"]
    assert active_admins() == 1


def test_two_administrators_deleting_their_accounts_leave_one():
    first, second = admin(), admin()

    outcomes = together(
        lambda: services.anonymize_account(first), lambda: services.anonymize_account(second)
    )

    assert sorted(type(item).__name__ for item in outcomes) == ["LastAdminError", "NoneType"]
    assert active_admins() == 1


def test_a_login_in_flight_does_not_survive_the_suspension(monkeypatch):
    """Le code est prouvé avant la suspension : l'appareil ne doit pas rester ouvert."""
    user = UserFactory(phone=PHONE, verified=True)
    actor = UserFactory(role=User.Role.MODERATOR, is_staff=True)
    services.otp.store_team_code(user.phone_hash, "123456")
    reached = services._register_device
    done = threading.Event()
    threads: list[threading.Thread] = []

    def suspend():
        team_services.suspend_account(actor, user.pk, reason="x")
        done.set()

    def register(*args, **kwargs):
        threads.append(in_thread(suspend))
        done.wait(timeout=1)
        return reached(*args, **kwargs)

    monkeypatch.setattr(services, "_register_device", register)

    services.verify_otp(PHONE, "123456", uuid.uuid4(), client_ip="10.0.0.1")
    threads[0].join(timeout=30)

    with transaction.atomic():
        assert not User.objects.get(pk=user.pk).is_active
    assert not Device.objects.filter(user=user, revoked_at__isnull=True).exists()
