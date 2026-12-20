from io import StringIO

import pytest
from django.apps import apps
from django.core.management import call_command, get_commands

# Emprise approximative de Conakry (lon/lat, WGS84).
LON_MIN, LON_MAX = -13.80, -13.50
LAT_MIN, LAT_MAX = 9.45, 9.75

EXPECTED = {"communes": 5, "quartiers": 38, "categories": 29, "root_categories": 6, "trades": 20}


def _model(name):
    assert apps.is_installed("apps.referentials"), "app referentials non installée"
    return apps.get_model("referentials", name)


def _counts():
    return {
        "communes": _model("Commune").objects.count(),
        "quartiers": _model("Quartier").objects.count(),
        "categories": _model("Category").objects.count(),
        "root_categories": _model("Category").objects.filter(parent__isnull=True).count(),
        "trades": _model("Trade").objects.count(),
    }


def test_load_creates_expected_counts(loaded):
    assert _counts() == EXPECTED


def test_communes_are_the_five_of_conakry(loaded):
    codes = set(_model("Commune").objects.values_list("code", flat=True))
    assert codes == {"kaloum", "dixinn", "matam", "ratoma", "matoto"}


def test_all_centroids_present_and_inside_conakry(loaded):
    for name in ("Commune", "Quartier"):
        for obj in _model(name).objects.all():
            assert obj.centroid is not None, f"{name} {obj.code}: centroïde absent"
            assert obj.centroid.srid == 4326
            assert LON_MIN <= obj.centroid.x <= LON_MAX, f"{name} {obj.code}"
            assert LAT_MIN <= obj.centroid.y <= LAT_MAX, f"{name} {obj.code}"


def test_every_quartier_belongs_to_a_commune_and_codes_are_unique(loaded):
    quartiers = _model("Quartier").objects.select_related("commune")
    assert all(q.commune_id for q in quartiers)
    codes = [q.code for q in quartiers]
    assert len(codes) == len(set(codes))


def test_categories_are_a_two_level_tree(loaded):
    category = _model("Category")
    assert not category.objects.filter(parent__parent__isnull=False).exists()


def test_reload_does_not_create_duplicates(loaded):
    call_command("load_referentials", stdout=StringIO())
    assert _counts() == EXPECTED


def test_reload_restores_modified_values_without_touching_ids(loaded):
    commune = _model("Commune")
    kaloum = commune.objects.get(code="kaloum")
    commune.objects.filter(pk=kaloum.pk).update(name="Modifié")
    call_command("load_referentials", stdout=StringIO())
    again = commune.objects.get(code="kaloum")
    assert again.pk == kaloum.pk
    assert again.name == "Kaloum"


def test_command_is_registered():
    assert "load_referentials" in get_commands()


@pytest.mark.django_db
def test_category_rejects_grandchildren(loaded):
    from django.core.exceptions import ValidationError

    category = _model("Category")
    child = category.objects.filter(parent__isnull=False).first()
    grandchild = category(code="petit-fils", name="Petit-fils", parent=child)
    with pytest.raises(ValidationError):
        grandchild.full_clean()


def test_str_and_missing_centroid_are_handled(db):
    from apps.referentials.api.serializers import QuartierSerializer

    commune = _model("Commune").objects.create(code="test", name="Test", position=1)
    assert str(commune) == "Test"
    quartier = _model("Quartier").objects.create(code="test-q", name="Q", commune=commune)
    assert QuartierSerializer(quartier).data["centroid"] is None
