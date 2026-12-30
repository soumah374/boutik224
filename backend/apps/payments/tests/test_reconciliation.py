"""Rapprochement avec le relevé d'un opérateur (BE-049). Aucun relevé réel n'a été vu."""

from datetime import date

import pytest
from django.core.management import CommandError, call_command
from django.db import IntegrityError
from freezegun import freeze_time

from apps.payments import reconciliation, services, tasks
from apps.payments.models import StatementImport

from . import momo, orange
from .factories import PaymentOrderFactory

pytestmark = pytest.mark.django_db
DAY = date(2027, 1, 4)


def paid(reference, at="2027-01-04 12:00:00", **kwargs):
    with freeze_time(at):
        order = PaymentOrderFactory(**kwargs)
        return services.mark_paid(order.pk, amount=order.amount, provider_reference=reference)


def load(text, day=DAY, operator="orange_money"):
    return reconciliation.import_statement(operator, day, text)


def gaps(day=DAY, operator="orange_money"):
    return [(g.kind, g.order_id, g.reference) for g in reconciliation.gaps(operator, day)]


def test_a_matching_statement_has_no_gap():
    paid("T1")
    load("reference,amount\nT1,1000\n")
    assert gaps() == []


def test_each_kind_of_gap_is_listed():
    amount, absent = paid("T1"), paid("T2")
    load("reference;amount;status\nT1;900;SUCCESS\nT9;1000;SUCCESS\nT8;1000;FAILED\n")

    found = reconciliation.gaps("orange_money", DAY)

    assert [(g.kind, g.order_id, g.reference, g.expected, g.found) for g in found] == [
        ("amount_mismatch", amount.pk, "T1", 1000, 900),
        ("not_in_statement", absent.pk, "T2", 1000, None),
        ("unknown_payment", None, "T9", None, 1000),
    ]


def test_a_payment_confirmed_after_midnight_is_found_in_the_previous_statement():
    paid("T1", at="2027-01-05 00:01:00")
    load("reference,amount\nT1,1000\n")
    load("reference,amount\n", day=date(2027, 1, 5))
    assert gaps() == []
    assert gaps(date(2027, 1, 5)) == []


def test_the_other_operator_is_not_mixed():
    paid("T1", operator="mtn_momo")
    load("reference,amount\n")
    assert gaps() == []


def test_a_new_import_replaces_the_day():
    paid("T1")
    load("reference,amount\n")
    load("reference,amount\nT1,1000.00\n")
    assert gaps() == []
    assert StatementImport.objects.count() == 1


@pytest.mark.parametrize(
    "text",
    [
        "",
        "ref,montant\nT1,1000\n",
        "reference,amount\nT1,abc\n",
        "reference,amount\nT1,10.5\n",
        "reference,amount\nT1,-5\n",
        "reference,amount\n+224 664 90 01 11,1000\n",
        "reference,amount\nT1,1000\nT1,1000\n",
        "reference,amount\nT1\n",
    ],
)
def test_an_unreadable_statement_changes_nothing(text):
    load("reference,amount\nT0,5\n")
    with pytest.raises(reconciliation.StatementError) as caught:
        load(text)
    assert "664" not in str(caught.value)
    assert StatementImport.objects.get().lines.get().reference == "T0"


def test_the_command_imports_and_prints_the_gaps(tmp_path, capsys):
    order = paid("T1")
    path = tmp_path / "releve.csv"
    path.write_text("\ufeffreference,amount,telephone\nT9,1000,664900111\n", encoding="utf-8")

    call_command("reconcile_payments", str(path), operator="orange_money", day="2027-01-04")

    shown = capsys.readouterr().out
    assert f"not_in_statement commande={order.pk} référence=T1" in shown
    assert "unknown_payment" in shown
    assert "2 écart(s)" in shown
    assert "664900111" not in shown


def test_the_command_refuses_a_bad_file(tmp_path):
    path = tmp_path / "releve.csv"
    path.write_text("n'importe quoi", encoding="utf-8")
    with pytest.raises(CommandError):
        call_command("reconcile_payments", str(path), operator="orange_money", day="2027-01-04")
    with pytest.raises(CommandError):
        call_command("reconcile_payments", str(path), operator="orange_money", day="hier")


@freeze_time("2027-01-05 09:00:00")
def test_the_daily_report_tells_gaps_and_missing_statements(settings, caplog):
    orange.configure(settings)
    momo.configure(settings)
    paid("T1")
    load("reference,amount\n")

    tasks.report_yesterday()

    assert "payment_reconciliation_gap operator=orange_money kind=not_in_statement" in caplog.text
    assert "payment_statement_missing operator=mtn_momo day=2027-01-04" in caplog.text


@freeze_time("2027-01-05 09:00:00")
def test_nothing_is_asked_for_an_operator_that_is_not_used(caplog):
    tasks.report_yesterday()
    assert "payment_statement_missing" not in caplog.text


# --------------------------------------------------------------------- suites de la revue QA
@pytest.mark.parametrize("status", ["Réussi", "TS", "COMPLETED", ""])
def test_an_unknown_status_is_refused_instead_of_being_ignored(status):
    with pytest.raises(reconciliation.StatementError, match="Ligne 2"):
        load(f"reference,amount,status\nT9,1000,{status}\n")
    assert not StatementImport.objects.exists()


@pytest.mark.parametrize("status", ["failed", "PENDING", "EXPIRED"])
def test_an_unpaid_line_is_left_out(status):
    load(f"reference,amount,status\nT9,1000,{status}\n")
    assert gaps() == []


def test_an_import_only_replaces_its_own_operator_and_day():
    load("reference,amount\nM1,5\n", operator="mtn_momo")
    load("reference,amount\nT1,5\n", day=date(2027, 1, 3))
    load("reference,amount\n")
    load("reference,amount\n")
    assert StatementImport.objects.count() == 3


def test_a_line_of_the_other_operator_does_not_hide_a_gap():
    order = paid("T1")
    load("reference,amount\nT1,1000\n", operator="mtn_momo")
    load("reference,amount\n")
    assert gaps() == [("not_in_statement", order.pk, "T1")]
    assert gaps(operator="mtn_momo") == [("unknown_payment", None, "T1")]


def test_a_refunded_order_was_paid():
    paid("T1").transition_to("refunded")
    load("reference,amount\nT1,1000\n")
    assert gaps() == []


def test_a_day_ends_at_midnight():
    paid("T1", at="2027-01-05 00:00:00")
    load("reference,amount\n")
    assert gaps() == []
    assert len(gaps(date(2027, 1, 5))) == 1


def test_a_failed_import_keeps_the_previous_one(monkeypatch):
    load("reference,amount\nT0,5\n")

    def fail(*args, **kwargs):
        raise IntegrityError("import simultané")

    monkeypatch.setattr(reconciliation.StatementLine.objects, "bulk_create", fail)
    with pytest.raises(reconciliation.StatementError):
        load("reference,amount\nT1,5\n")
    assert StatementImport.objects.get().lines.get().reference == "T0"


def test_numeric_references_are_accepted():
    """MTN donne des identifiants numériques : rien ne les distingue d'un numéro."""
    paid("612345678")
    load("reference,amount\n612345678,1000\n")
    assert gaps() == []
