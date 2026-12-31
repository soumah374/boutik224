"""Le rechargement des fichiers ne défait pas une décision prise au back-office (BE-062)."""

from io import StringIO

import pytest
from django.core.management import call_command

from apps.referentials import write_services
from apps.referentials.models import Category, Commune, Quartier, Trade

pytestmark = pytest.mark.django_db


def _reload() -> None:
    call_command("load_referentials", stdout=StringIO())


@pytest.mark.parametrize(
    ("kind", "model", "code"),
    [
        ("commune", Commune, "kaloum"),
        ("quartier", Quartier, "kaloum-almamya"),
        ("category", Category, "boissons"),
        ("trade", Trade, "couture"),
    ],
)
def test_a_corrected_item_is_not_overwritten(loaded, kind, model, code):
    write_services.update(kind, code, name="Corrigé", position=77)

    _reload()

    item = model.objects.get(code=code)
    assert (item.name, item.position) == ("Corrigé", 77)


def test_a_moved_item_stays_where_the_administrator_put_it(loaded):
    write_services.update("quartier", "kaloum-almamya", commune="dixinn")
    write_services.update("category", "boissons", parent=None)

    _reload()

    assert Quartier.objects.get(code="kaloum-almamya").commune.code == "dixinn"
    assert Category.objects.get(code="boissons").parent is None


@pytest.mark.parametrize(
    ("kind", "model", "code"),
    [
        ("quartier", Quartier, "kaloum-almamya"),
        ("category", Category, "boissons"),
        ("trade", Trade, "couture"),
    ],
)
def test_a_deleted_item_is_not_recreated(loaded, kind, model, code):
    write_services.delete(kind, code)

    _reload()

    assert not model.objects.filter(code=code).exists()


def test_a_deleted_commune_stays_deleted_and_so_do_its_quartiers(loaded):
    codes = list(Quartier.objects.filter(commune__code="kaloum").values_list("code", flat=True))
    for code in codes:
        write_services.delete("quartier", code)
    write_services.delete("commune", "kaloum")

    _reload()

    assert not Commune.objects.filter(code="kaloum").exists()
    assert not Quartier.objects.filter(code__in=codes).exists()


@pytest.mark.parametrize("fate", ["deleted", "moved"])
def test_a_new_child_in_the_files_never_breaks_the_hierarchy(loaded, fate):
    """Un fichier peut gagner une sous-catégorie après que sa racine a été supprimée, ou placée
    sous une autre : elle n'est pas créée (ni orpheline ni au troisième niveau)."""
    children = list(Category.objects.filter(parent__code="maison").values_list("code", flat=True))
    for code in children:
        write_services.delete("category", code)
    if fate == "deleted":
        write_services.delete("category", "maison")
    else:
        write_services.update("category", "maison", parent="alimentation")
    Category.objects.filter(code__in=children).delete()
    # Comme si les enfants étaient nouveaux dans le fichier : sans trace d'une décision.
    from apps.referentials.models import AdminManagedCode

    AdminManagedCode.objects.filter(code__in=children).delete()

    _reload()

    assert not Category.objects.filter(code__in=children).exists()


def test_an_item_created_by_the_administrator_is_left_alone(loaded):
    write_services.delete("trade", "couture")
    write_services.create("trade", code="couture", name="Haute couture")

    _reload()

    assert Trade.objects.get(code="couture").name == "Haute couture"


def test_untouched_items_are_still_resynchronised(loaded):
    write_services.update("trade", "couture", name="Corrigé")
    Trade.objects.filter(code="coiffure").update(name="Périmé")

    _reload()

    assert Trade.objects.get(code="coiffure").name == "Coiffure"


def test_deactivation_alone_does_not_freeze_the_item(loaded):
    write_services.update("trade", "coiffure", is_active=False)
    Trade.objects.filter(code="coiffure").update(name="Périmé")

    _reload()

    item = Trade.objects.get(code="coiffure")
    assert (item.name, item.is_active) == ("Coiffure", False)


def test_a_write_that_changes_nothing_does_not_freeze_the_item(loaded):
    write_services.update("trade", "coiffure", name="Coiffure")
    Trade.objects.filter(code="coiffure").update(name="Périmé")

    _reload()

    assert Trade.objects.get(code="coiffure").name == "Coiffure"
