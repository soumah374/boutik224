"""Recharger les référentiels ne réactive jamais un élément désactivé (BE-006-a)."""

from io import StringIO

import pytest
from django.core.management import call_command

from apps.referentials.models import Category, Commune, Quartier, Trade

COMMUNES_URL = "/api/v1/ref/communes/"
CATEGORIES_URL = "/api/v1/ref/categories/"


def _reload() -> None:
    call_command("load_referentials", stdout=StringIO())


@pytest.mark.parametrize(
    ("model", "code"),
    [
        (Commune, "kaloum"),
        (Quartier, None),
        (Category, None),
        (Trade, None),
    ],
    ids=["commune", "quartier", "category", "trade"],
)
def test_reload_keeps_deactivated_item_inactive(loaded, model, code):
    obj = model.objects.get(code=code) if code else model.objects.first()
    model.objects.filter(pk=obj.pk).update(is_active=False, name="Modifié")
    _reload()
    obj.refresh_from_db()
    assert obj.is_active is False
    assert obj.name != "Modifié"  # les autres champs sont bien resynchronisés


def test_reload_creates_missing_items_active(loaded):
    Quartier.objects.all().delete()
    Commune.objects.all().delete()
    Category.objects.filter(parent__isnull=False).delete()
    Category.objects.all().delete()
    Trade.objects.all().delete()
    _reload()
    for model in (Commune, Quartier, Category, Trade):
        assert model.objects.exists()
        assert not model.objects.filter(is_active=False).exists()


def test_new_quartier_under_inactive_commune_is_not_exposed(api_client, loaded):
    kaloum = Commune.objects.get(code="kaloum")
    Quartier.objects.filter(commune=kaloum).delete()
    Commune.objects.filter(pk=kaloum.pk).update(is_active=False)
    _reload()
    assert Quartier.objects.filter(commune=kaloum, is_active=True).exists()
    codes = [c["code"] for c in api_client.get(COMMUNES_URL).json()]
    assert "kaloum" not in codes


def test_new_subcategory_under_inactive_root_is_not_exposed(api_client, loaded):
    root = Category.objects.filter(parent__isnull=True).first()
    child_codes = list(Category.objects.filter(parent=root).values_list("code", flat=True))
    Category.objects.filter(parent=root).delete()
    Category.objects.filter(pk=root.pk).update(is_active=False)
    _reload()
    assert set(Category.objects.filter(parent=root).values_list("code", flat=True)) == set(
        child_codes
    )
    data = api_client.get(CATEGORIES_URL).json()
    exposed = {root.code} | {c["code"] for r in data for c in r["children"]}
    assert root.code not in {r["code"] for r in data}
    assert not set(child_codes) & exposed
