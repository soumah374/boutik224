"""Aides des tests des référentiels du back-office (BE-062)."""

from django.apps import apps

from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from apps.referentials.tests.factories import (
    CategoryFactory,
    CommuneFactory,
    QuartierFactory,
    TradeFactory,
)
from apps.trust.tests.helpers import client_for

BASE = "/api/v1/backoffice/referentials/"
PLURALS = {
    "commune": "communes",
    "quartier": "quartiers",
    "category": "categories",
    "trade": "trades",
}
FACTORIES = {
    "commune": CommuneFactory,
    "quartier": QuartierFactory,
    "category": CategoryFactory,
    "trade": TradeFactory,
}
KINDS = tuple(PLURALS)


def url(kind: str, code: str = "", action: str = "") -> str:
    path = f"{BASE}{PLURALS[kind]}/"
    if code:
        path += f"{code}/"
    return f"{path}{action}/" if action else path


def staff(role=User.Role.ADMIN, **fields):
    return UserFactory(role=role, is_staff=True, **fields)


def model(kind: str):
    return apps.get_model("referentials", kind)


def create(user, kind: str, /, **body):
    return client_for(user).post(url(kind), body, format="json")


def patch(user, kind: str, item: str, /, **body):
    return client_for(user).patch(url(kind, item), body, format="json")


def delete(user, kind: str, code: str):
    return client_for(user).delete(url(kind, code))


def act(user, kind: str, code: str, action: str):
    return client_for(user).post(url(kind, code, action))


def trace() -> list[tuple]:
    """(type, action, code, avant, après), dans l'ordre d'écriture."""
    changes = apps.get_model("backoffice", "ReferentialChange").objects.order_by("pk")
    return [(c.kind, c.action, c.code, c.before, c.after) for c in changes]
