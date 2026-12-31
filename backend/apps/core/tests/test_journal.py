"""Journal d'audit : écrit dans la transaction de l'action, jamais modifié (BE-067)."""

import pytest
from django.db import transaction

from apps.accounts.tests.factories import UserFactory
from apps.core import journal
from apps.core.models import AuditEntry

pytestmark = pytest.mark.django_db


def entry(**extra):
    return journal.record(
        UserFactory().pk, journal.Action.ACCOUNT_SUSPENDED, target_type="account", **extra
    )


def test_an_entry_is_never_changed_nor_deleted():
    row = entry(reason="Motif")
    rows = AuditEntry.objects.filter(pk=row.pk)
    for attempt in (
        row.save,
        row.delete,
        lambda: rows.update(reason="autre"),
        lambda: rows.bulk_update([row], ["reason"]),
        rows.delete,
    ):
        with pytest.raises(TypeError):
            attempt()
    assert AuditEntry.objects.get().reason == "Motif"


def test_the_reason_never_keeps_a_phone_number():
    assert "622" not in entry(reason="Appel du +224 622 12 34 56").reason


@pytest.mark.django_db(transaction=True)
def test_writing_outside_the_transaction_of_the_action_is_refused():
    with pytest.raises(RuntimeError):
        entry()
    with transaction.atomic():
        entry()
