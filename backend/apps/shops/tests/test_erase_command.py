"""BE-015-a : reprise des comptes anonymisés avant la correction (commande rejouable)."""

from io import StringIO

import pytest
from django.contrib.gis.geos import Point
from django.core.management import CommandError, call_command

from apps.accounts import services as account_services
from apps.accounts.models import User
from apps.accounts.tests.factories import ProUserFactory
from apps.referentials.tests.factories import QuartierFactory, TradeFactory
from apps.shops import services
from apps.shops.models import Shop, ShopPhoto

from .factories import (
    ActiveShopFactory,
    ShopFactory,
    ShopPhotoFactory,
    ShopRealizationFactory,
)

pytestmark = pytest.mark.django_db

PHONE = "+224622998877"


@pytest.fixture
def legacy(monkeypatch):
    """Fabrique des vitrines restées en ligne après la suppression de leur compte."""

    def make(count=1):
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
        {"description": "x"},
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


def test_a_merely_deactivated_account_is_never_touched():
    """Désactivé (modération, sécurité) n'est pas supprimé : l'effacement est irréversible."""
    shop = ActiveShopFactory(name="Désactivée", phone=PHONE)
    User.objects.filter(pk=shop.owner_id).update(is_active=False)
    assert "0 vitrine(s) à effacer" in run("--dry-run")
    run()
    kept = Shop.objects.get(pk=shop.pk)
    assert (kept.status, kept.name, kept.phone) == ("active", "Désactivée", PHONE)
    assert kept.photos.exists() and kept.trades.exists()


def emptied_shop():
    """Vitrine d'un compte supprimé, fermée et sans aucun reste."""
    shop = ShopFactory(name="")
    account_services.anonymize_account(shop.owner)
    assert "0 vitrine(s) à effacer" in run("--dry-run")
    return Shop.objects.filter(pk=shop.pk)


def keep_open(shops):
    shops.update(status=Shop.Status.REGISTERED)


def keep_location(shops):
    shops.update(location=Point(-13.7, 9.5, srid=4326))


def keep_quartier(shops):
    shops.update(quartier=QuartierFactory())


def keep_trade(shops):
    shops.get().trades.add(TradeFactory())


def keep_photo(shops):
    ShopPhotoFactory(shop=shops.get())


def keep_realization(shops):
    ShopRealizationFactory(shop=shops.get(), position=0)


@pytest.mark.parametrize(
    "leave",
    [keep_open, keep_location, keep_quartier, keep_trade, keep_photo, keep_realization],
)
def test_each_kind_of_leftover_is_found_on_its_own(leave):
    shops = emptied_shop()
    leave(shops)
    assert "1 vitrine(s) à effacer" in run("--dry-run")
    assert "1 vitrine(s) effacée(s)" in run()
    assert "0 vitrine(s) à effacer" in run("--dry-run")


def test_the_log_of_a_failure_names_the_error_type_never_its_message(legacy, monkeypatch, caplog):
    (shop,) = legacy()

    def broken(user_id):
        raise RuntimeError("Atelier Sylla, chez Kadiatou")

    monkeypatch.setattr(services, "erase_owner_shop", broken)
    with pytest.raises(CommandError):
        run()
    assert f"shop_erasure_failed shop={shop.pk} error=RuntimeError" in caplog.messages
    assert "Sylla" not in caplog.text and "Kadiatou" not in caplog.text


# ------------------------------------------------ comptes vivants (réserve n1, BE-021-e)
@pytest.mark.parametrize("status", ["registered", "phone_verified", "suspended", "closed"])
@pytest.mark.parametrize("active", [True, False])
def test_the_shop_of_a_living_account_is_never_selected(status, active):
    shop = ActiveShopFactory(name="Vivante", phone=PHONE)
    Shop.objects.filter(pk=shop.pk).update(status=status)
    User.objects.filter(pk=shop.owner_id).update(is_active=active)

    assert "0 vitrine(s) à effacer" in run("--dry-run")
    run()

    kept = Shop.objects.get(pk=shop.pk)
    assert (kept.status, kept.name, kept.phone) == (status, "Vivante", PHONE)
    assert kept.photos.exists() and kept.trades.exists()


@pytest.mark.parametrize("change", [{"is_staff": True}, {"phone_verified_at": None}])
def test_an_unusual_living_account_is_never_selected(change):
    shop = ActiveShopFactory(name="Vivante")
    User.objects.filter(pk=shop.owner_id).update(**change)
    assert "0 vitrine(s) à effacer" in run("--dry-run")


def test_the_shop_is_found_by_its_owner_not_by_an_equal_number(legacy):
    """L'identifiant de la vitrine à effacer est aussi celui d'un autre compte, vivant."""
    (gone,) = legacy()
    Shop.objects.filter(pk=gone.pk).delete()
    neighbour = ActiveShopFactory(name="Voisine", owner=ProUserFactory(pk=900_000, verified=True))
    # Même vitrine à effacer, sous l'identifiant du compte voisin.
    erased = ShopFactory(pk=neighbour.owner_id, owner=gone.owner, name="Atelier Sylla")
    assert erased.pk != erased.owner_id

    assert "1 vitrine(s) effacée(s)" in run()

    assert (status_of(erased), Shop.objects.get(pk=erased.pk).name) == ("closed", "")
    neighbour.refresh_from_db()
    assert (neighbour.status, neighbour.name) == ("active", "Voisine")
