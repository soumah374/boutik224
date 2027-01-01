"""BE-076 : ce que la recherche par nom trouve, et ne trouve pas. Noms de boutiques inventés."""

import pytest

from .shop_helpers import named, names, search

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    ("name", "typed"),
    [
        # Accents et casse
        ("Pâtisserie Hérémakonon", "patisserie heremakonon"),
        ("PATISSERIE HEREMAKONON", "Pâtisserie Hérémakonon"),
        # Apostrophes, droites ou typographiques, et traits d'union
        ("L'Étoile de Kaloum", "l etoile"),
        ("L’Étoile de Kaloum", "l'etoile"),
        ("L'Étoile de Kaloum", "letoile"),
        ("Taxi-Moto N'Zérékoré", "taxi moto nzerekore"),
        ("Taxi Moto Nzérékoré", "taxi-moto n'zérékoré"),
        ("Wontanara Multi-Services", "multiservices"),
        # Début de mot
        ("Quincaillerie Lansanaya", "quinca"),
        ("Quincaillerie Lansanaya", "lansa"),
        ("Alimentation Tata Binta", "tata bin"),
        # Sigles
        ("E.T.S. Kakandé", "ets kakande"),
        ("ETS Kakandé", "E.T.S."),
        ("Garage S.A.G.", "sag"),
        # Chiffres
        ("Boutique 224", "224"),
        ("Espace K2", "k2"),
        # Orthographes guinéennes et écritures non latines
        ("Ɓowal Couture Ñaŋa", "bowal couture nana"),
        ("Sɛnɛ Kɔrɔ", "sene"),
        ("ߒߞߏ ߛߎ", "ߒߞߏ"),
        ("محل النور", "النور"),
        # Mots vides : présents ou absents
        ("Chez Tantie Mariama", "tantie mariama"),
        ("Tantie Mariama", "chez tantie mariama"),
        ("La Paix Coiffure", "paix"),
        ("Le Bon Coin", "bon coin"),
        ("Chez Fatou", "chez"),
        # Petites fautes de frappe
        ("Salon Fatoumata", "fatoumta"),
        ("Atelier Mamadou", "mamadu"),
        ("Madina Coiffure", "coifure"),
        ("Quincaillerie Diallo", "dialo"),
    ],
)
def test_the_name_is_found(api_client, name, typed):
    named(name)
    named("Zzyzx Informatique")

    assert names(api_client, q=typed) == [name]


@pytest.mark.parametrize(
    ("name", "typed"),
    [
        # Noms proches mais distincts
        ("Boutique Barry", "harry"),
        ("Boutique Camara", "kamara"),
        ("Atelier Mariama", "marie claire"),
        # Moins de quatre lettres : aucune tolérance
        ("Boutique Bah", "bar"),
        ("Boutique Sow", "som"),
        # Milieu de mot
        ("Boulangerie Kipé", "angerie"),
        # Les autres mots restent exigés
        ("Chez Fatou", "chez mamadou"),
        ("Salon Fatoumata", "garage fatoumata"),
        # Les mots vides seuls ne désignent pas n'importe quelle vitrine
        ("Boutique Barry", "chez"),
    ],
)
def test_no_absurd_result(api_client, name, typed):
    named(name)

    assert names(api_client, q=typed) == []


@pytest.mark.parametrize("typed", ["a", "é", " - ", "' '", "...", "x" * 101])
def test_length_is_checked_on_what_remains_of_the_text(api_client, typed):
    response = search(api_client, q=typed)

    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"
    assert set(response.json()["details"]) == {"q"}


@pytest.mark.parametrize("typed", ["k2", "ab " * 33, "mot " * 20])
def test_the_limits_themselves_are_accepted(api_client, typed):
    assert search(api_client, q=typed).status_code == 200


@pytest.mark.parametrize("typed", ["100%", "a_b", "x' OR '1'='1", "\\", "fatou & ! | :*", "%%"])
def test_hostile_text_is_only_text(api_client, typed):
    named("Chez Fatou")

    assert search(api_client, q=typed).status_code in (200, 400)
    assert names(api_client, q="%fatou_") == ["Chez Fatou"]


def test_nul_character_is_refused(api_client):
    assert search(api_client, q="fa\x00tou").status_code == 400
