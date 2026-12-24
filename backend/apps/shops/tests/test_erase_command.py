"""BE-015-a : reprise des comptes anonymisés avant la correction (commande rejouable)."""

from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from apps.accounts import services as account_services
from apps.shops import services
from apps.shops.models import Shop, ShopPhoto

from .factories import ActiveShopFactory, ShopFactory

pytestmark = pytest.mark.django_db

PHONE = "+224622998877"


@pytest.fixture
def legacy(monkeypatch):
    """Fabrique des vitrines restées en ligne après la suppression de leur compte."""

    def make(count: int = 1):
        shops = [
            ActiveShopFactory(name="Atelier Sylla", phone=PHONE, opening_hours={"mon": []})
            for _ in range(count)
        ]
        with monkeypatch.context() as patch:
            patch.setattr(services, "erase_owner_shop", lambda user_id: None)
            for shop in shops:
                account_services.anonymize_account(shop.owner)
        return shops

    return make


def run(*args) -> str:
    out = StringIO()
    call_command("erase_deleted_account_shops", *args, stdout=out, stderr=out)
    return out.getvalue()


def status_of(shop) -> str:
    return Shop.objects.get(pk=shop.pk).status


def test_dry_run_counts_without_changing_anything(legacy):
    shops = legacy(2)
    ActiveShopFactory()
    assert "2 vitrine(s) à effacer" in run("--dry-run")
    assert [status_of(shop) for shop in shops] == ["active", "active"]
    assert Shop.objects.get(pk=shops[0].pk).phone == PHONE


def test_the_command_erases_them_and_leaves_live_accounts_alone(legacy):
    shops = legacy(3)
    live = ActiveShopFactory(name="Vivante")
    assert "3 vitrine(s) effacée(s), 0 échec(s)" in run("--batch-size", "2")
    for shop in shops:
        kept = Shop.objects.get(pk=shop.pk)
        assert (kept.status, kept.name, kept.phone) == ("closed", "", "")
        assert not ShopPhoto.objects.filter(shop=kept).exists()
    live.refresh_from_db()
    assert (live.status, live.name) == ("active", "Vivante")


def test_running_it_again_finds_nothing(legacy):
    legacy(2)
    run()
    assert "0 vitrine(s) à effacer" in run("--dry-run")
    assert "0 vitrine(s) effacée(s), 0 échec(s)" in run()


@pytest.mark.parametrize(
    "leftover",
    [
        {"name": "x"},
        {"phone": PHONE},
        {"whatsapp_phone": PHONE},
        {"opening_hours": {"mon": []}},
    ],
)
def test_a_closed_shop_with_data_left_is_also_emptied(leftover):
    shop = ShopFactory(name="")
    account_services.anonymize_account(shop.owner)
    Shop.objects.filter(pk=shop.pk).update(**leftover)
    assert "1 vitrine(s) effacée(s)" in run()
    assert "0 vitrine(s) à effacer" in run("--dry-run")


def test_one_failure_does_not_stop_the_others_and_is_reported(legacy, monkeypatch, caplog):
    first, second, third = legacy(3)
    real = services.erase_owner_shop

    def flaky(user_id):
        if user_id == second.owner_id:
            raise RuntimeError(f"détail sensible {PHONE}")
        real(user_id)

    monkeypatch.setattr(services, "erase_owner_shop", flaky)
    out = StringIO()
    with pytest.raises(CommandError, match="1 échec"):
        call_command("erase_deleted_account_shops", stdout=out)
    assert [status_of(s) for s in (first, second, third)] == ["closed", "active", "closed"]
    assert "2 vitrine(s) effacée(s), 1 échec(s)" in out.getvalue()
    assert PHONE not in out.getvalue() + caplog.text


def test_the_output_never_contains_personal_data(legacy):
    legacy()
    output = run("--dry-run") + run()
    assert PHONE not in output
    assert "Sylla" not in output


@pytest.mark.parametrize("size", ["0", "-1"])
def test_the_batch_size_must_be_positive(size):
    with pytest.raises(CommandError):
        run("--batch-size", size)
