"""BE-030, revue QA : mots vides accentués, découpage des mots, Unicode décomposé."""

import unicodedata

import pytest

from apps.referentials.tests.factories import CategoryFactory, TradeFactory

from .helpers import ids, publish, shop

pytestmark = pytest.mark.django_db


def nfd(text: str) -> str:
    return unicodedata.normalize("NFD", text)


@pytest.mark.parametrize(
    ("title", "query"),
    [
        ("Coiffure domicile", "coiffure à domicile"),
        ("Coiffure domicile", "coiffure a domicile"),
        ("Sac pour main", "sac à main"),
        ("Robe brodée", "la même robe"),
        ("Robe brodée", "la meme robe"),
        ("Robe brodée", "robe étaient"),
    ],
)
def test_stopwords_are_never_required_with_or_without_accent(api_client, title, query):
    found = publish(title=title)

    assert ids(api_client, q=query) == [found.pk]


@pytest.mark.parametrize("query", ["à", "même", "a la meme"])
def test_a_query_of_accented_stopwords_finds_nothing(api_client, query):
    publish(title="A la même adresse")

    assert ids(api_client, q=query) == []


def test_the_word_limit_counts_meaningful_words_only(api_client):
    publish(title="robe mariée cherche")

    assert ids(api_client, q="je la le de un une des robe mariée pour ma fille") == []


@pytest.mark.parametrize(
    ("title", "query"),
    [
        ("Sacs/chaussures", "sacs"),
        ("Sacs/chaussures", "chaussures"),
        ("Robe/pagne", "pagne"),
        ("Neuf.Occasion", "occasion"),
        ("iPhone-12", "iphone 12"),
        ("iPhone 12", "iphone-12"),
        ("Modèle2024", "modele2024"),
        ("Modele2024", "modèle2024"),
        ("Contact:vente@marche.gn", "vente"),
        ("Tissu_bazin+wax", "wax"),
        ("T-shirt coton", "t-shirt"),
    ],
)
def test_every_visible_word_of_a_title_finds_it(api_client, title, query):
    found = publish(title=title)
    publish(title="Autre chose")

    assert ids(api_client, q=query) == [found.pk]


def test_words_are_split_the_same_way_in_shop_trade_and_category_names(api_client):
    by_shop = publish(title="Offre", shop=shop(name="Indigo/Bazin"))
    by_trade = publish(title="Offre", shop=shop(trades=[TradeFactory(name="Bazin.Teinture")]))
    by_category = publish(title="Offre", category=CategoryFactory(name="Pagnes/Bazin"))

    assert set(ids(api_client, q="bazin")) == {by_shop.pk, by_trade.pk, by_category.pk}


@pytest.mark.parametrize(
    ("title", "query"),
    [
        ("Électricien", nfd("Électricien")),
        (nfd("Électricien"), "electricien"),
        (nfd("Sacs brodés"), nfd("brodés")),
    ],
    ids=["requête", "titre", "les deux"],
)
def test_decomposed_unicode_is_the_same_word(api_client, title, query):
    found = publish(title=title)
    publish(title="Autre chose")

    assert ids(api_client, q=query) == [found.pk]


# ------------------------------------- contre-revue : mots qui se confondent sans leurs accents
@pytest.fixture
def flours() -> dict[str, int]:
    return {
        "maïs": publish(title="Farine de maïs").pk,
        "mais": publish(title="Farine de mais jaune").pk,  # saisi sans accent
        "blé": publish(title="Farine de blé").pk,
        "autre": publish(title="Sac en cuir").pk,
    }


@pytest.mark.parametrize("query", ["farine de maïs", "maïs"])
def test_an_accented_word_is_searched_even_if_it_looks_like_a_stopword(api_client, flours, query):
    assert set(ids(api_client, q=query)) == {flours["maïs"], flours["mais"]}


def test_without_its_accent_an_ambiguous_word_is_still_searched(api_client, flours):
    assert set(ids(api_client, q="farine de mais")) == {flours["maïs"], flours["mais"]}


@pytest.mark.parametrize("query", ["sac en cuir mais pas cher", "cuir mais", "cuir son été"])
def test_an_ambiguous_word_never_blocks_a_search_with_other_words(api_client, flours, query):
    """Aucun résultat avec le mot ambigu : il était un mot vide, on cherche sans lui."""
    bag = publish(title="Sac en cuir pas cher")

    assert bag.pk in ids(api_client, q=query)
    assert flours["blé"] not in ids(api_client, q=query)


def test_an_ambiguous_word_alone_is_searched_and_never_matches_everything(api_client, flours):
    assert set(ids(api_client, q="mais")) == {flours["maïs"], flours["mais"]}
    assert ids(api_client, q="de la mais") == ids(api_client, q="mais")


@pytest.mark.parametrize(
    ("title", "query"),
    [
        ("Dés à jouer", "dés"),
        ("Dés à jouer", "des"),
        ("Nouveau né", "né"),
        ("Farine de son", "son"),
    ],
)
def test_other_ambiguous_words_stay_searchable(api_client, title, query):
    found = publish(title=title)
    publish(title="Sac en cuir")

    assert ids(api_client, q=query) == [found.pk]


@pytest.mark.parametrize("query", ["robe d'été", "robe d’ete", "robe été", "été", "ete"])
def test_summer_stays_searchable(api_client, query):
    summer = publish(title="Robe d'été")
    publish(title="Robe d'hiver")
    publish(title="Sac en cuir")

    assert ids(api_client, q=query) == [summer.pk]
