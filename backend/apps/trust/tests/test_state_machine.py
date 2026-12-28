"""Machine d'états de la transaction (BE-032, États 4.6)."""

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from .helpers import make_client, make_shop, model

pytestmark = pytest.mark.django_db

STATES = ["pending", "confirmed", "expired", "cancelled"]
ALLOWED = {("pending", "confirmed"), ("pending", "expired"), ("confirmed", "cancelled")}


def in_state(state: str):
    created = model().objects.create(
        shop_id=make_shop().pk, client=make_client(), method="sms", day=timezone.now().date()
    )
    path = {
        "pending": [],
        "confirmed": ["confirmed"],
        "expired": ["expired"],
        "cancelled": ["confirmed", "cancelled"],
    }[state]
    for target in path:
        created.transition_to(target)
    return created


@pytest.mark.parametrize(("source", "target"), sorted(ALLOWED))
def test_allowed_transition_is_saved_and_dated(source, target):
    subject = in_state(source)
    subject.transition_to(target)
    subject.refresh_from_db()
    assert subject.status == target
    assert getattr(subject, f"{target}_at") is not None


@pytest.mark.parametrize(
    ("source", "target"),
    [(s, t) for s in STATES for t in [*STATES, "inconnu"] if (s, t) not in ALLOWED],
)
def test_forbidden_transition_is_refused(source, target):
    from apps.trust.errors import InvalidTransactionTransitionError

    subject = in_state(source)
    with pytest.raises(InvalidTransactionTransitionError) as raised:
        subject.transition_to(target)
    assert raised.value.details == {"from": source, "to": target}
    subject.refresh_from_db()
    assert subject.status == source


@pytest.mark.parametrize("changes", [{"status": "inconnu"}, {"status": "confirmed"}])
def test_database_refuses_incoherent_rows(changes):
    subject = in_state("pending")
    with pytest.raises(IntegrityError), transaction.atomic():
        model().objects.filter(pk=subject.pk).update(**changes)
