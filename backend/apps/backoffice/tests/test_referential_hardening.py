"""Correctifs de la QA de BE-062 : substituts Unicode (m1), message de refus (m4), verrou des
écritures (m6)."""

import json
import threading

import pytest
from django.db import connection

from apps.core.exceptions import DomainError
from apps.payments.errors import CommuneHasBoostsError
from apps.referentials import write_services
from apps.referentials.tests.factories import CategoryFactory, CommuneFactory, QuartierFactory
from apps.trust.tests.helpers import client_for

from .referential_helpers import KINDS, model, staff, url

pytestmark = pytest.mark.django_db

LONE = "a\ud800b"
TEXT_FIELDS = {
    "commune": ("code", "name"),
    "quartier": ("code", "name", "commune"),
    "category": ("code", "name", "parent"),
    "trade": ("code", "name", "synonyms"),
}


def send(user, method: str, path: str, body: dict):
    """Corps JSON brut : le substitut voyage sous sa forme échappée."""
    send_as = getattr(client_for(user), method)
    return send_as(path, json.dumps(body), content_type="application/json")


def body_for(kind: str) -> dict:
    body: dict = {"code": "nouveau", "name": "Nouveau"}
    if kind == "quartier":
        body["commune"] = CommuneFactory().code
    return body


def assert_refused(response, field: str) -> None:
    assert response.status_code == 400, response.content
    assert response.json()["code"] == "validation_error"
    assert field.encode("unicode_escape").decode() in json.dumps(response.json()["details"])


@pytest.mark.parametrize(("kind", "field"), [(k, f) for k in KINDS for f in TEXT_FIELDS[k]])
def test_a_lone_surrogate_is_refused_at_creation(kind, field):
    body = body_for(kind) | {field: LONE}

    response = send(staff(), "post", url(kind), body)

    assert_refused(response, field)


@pytest.mark.parametrize(
    ("kind", "field"), [(k, f) for k in KINDS for f in TEXT_FIELDS[k] if f != "code"]
)
def test_a_lone_surrogate_is_refused_at_modification(kind, field):
    factory = {"quartier": QuartierFactory, "category": CategoryFactory}
    body = body_for(kind)
    item = factory[kind]() if kind in factory else None
    if item is None:
        send(staff(), "post", url(kind), body)
    code = item.code if item else body["code"]

    response = send(staff(), "patch", url(kind, code), {field: LONE})

    assert_refused(response, field)


@pytest.mark.parametrize("kind", KINDS)
def test_an_unknown_field_named_with_a_surrogate_is_refused(kind):
    response = send(staff(), "post", url(kind), body_for(kind) | {LONE: "x"})

    assert response.status_code == 400, response.content
    assert not model(kind).objects.filter(code="nouveau").exists()


def test_the_refusal_message_does_not_promise_a_refund():
    message = CommuneHasBoostsError(1).message
    assert "rembours" not in message.lower()
    assert "boost" in message.lower()


@pytest.mark.django_db(transaction=True)
def test_two_simultaneous_category_moves_cannot_build_three_levels(monkeypatch):
    """Sans le verrou des écritures, chaque déplacement est valide vu seul."""
    top, middle, bottom = CategoryFactory(), CategoryFactory(), CategoryFactory()
    reached, release = threading.Event(), threading.Event()
    real = write_services._keep_from_reload

    def hold_the_first(kind, code):
        real(kind, code)
        if code == middle.code:
            reached.set()
            release.wait(timeout=20)

    monkeypatch.setattr(write_services, "_keep_from_reload", hold_the_first)
    refused: list = []

    def move(item, parent):
        try:
            write_services.update("category", item.code, parent=parent.code)
        except DomainError as exc:
            refused.append(exc)
        finally:
            connection.close()

    first = threading.Thread(target=move, args=(middle, top))
    second = threading.Thread(target=move, args=(bottom, middle))
    first.start()
    assert reached.wait(timeout=20)
    second.start()
    second.join(timeout=1.5)
    release.set()
    first.join(timeout=20)
    second.join(timeout=20)

    categories = model("category").objects
    assert not categories.filter(parent__parent__isnull=False).exists()
    assert len(refused) == 1
