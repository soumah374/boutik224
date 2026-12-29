"""BE-030, revue QA : mots vides accentués, découpage des mots, Unicode décomposé."""

import unicodedata

import pytest

from apps.referentials.tests.factories import CategoryFactory, TradeFactory

from .helpers import LAT, LNG, ids, publish, search, shop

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


@pytest.mark.parametrize("query", ["sac en cuir mais pas cher", "cuir mais", "cuir son"])
def test_an_ambiguous_word_never_blocks_a_search_with_other_words(api_client, flours, query):
    """Sans accent, à côté d'autres mots : un mot vide, jamais exigé."""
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


# -------------------------- contre-revue finale : la saisie seule décide, jamais le catalogue
@pytest.mark.parametrize("query", ["dés", "des", "Dés", "les dés"])
def test_dice_are_not_the_article(api_client, query):
    dice = publish(title="Dés à jouer")
    publish(title="Sac de riz")
    publish(title="Sac des ateliers", description="paire de sport")

    assert ids(api_client, q=query) == [dice.pk]


@pytest.mark.parametrize("query", ["né", "ne"])
def test_born_is_not_the_negation(api_client, query):
    found = publish(title="Pyjama nouveau né")
    publish(title="Tissu", description="Ne se lave pas")

    assert ids(api_client, q=query) == [found.pk]


def test_an_article_never_hides_a_listing_when_another_is_published(api_client):
    first = publish(title="Chaussures enfants")
    assert ids(api_client, q="chaussures des enfants") == [first.pk]

    second = publish(title="Chaussures pour enfants de 5 ans")

    assert set(ids(api_client, q="chaussures des enfants")) == {first.pk, second.pk}


@pytest.mark.parametrize("query", ["robe des été", "robe d'ete mais pas cher", "robe en ete"])
def test_an_ignored_word_does_not_drop_the_others(api_client, query):
    summer = publish(title="Robe d'été", description="pas cher")
    publish(title="Robe d'hiver", description="pas cher")

    assert ids(api_client, q=query) == [summer.pk]


@pytest.mark.parametrize("query", ["maïs", "mais", "dés", "des", "son", "ne", "été", "ete"])
def test_an_ambiguous_word_without_match_returns_nothing(api_client, query):
    publish(title="Sac en cuir")

    assert ids(api_client, q=query) == []


@pytest.mark.parametrize("word", ["où", "là", "sûr", "dû", "çà", "dès", "les", "cette"])
def test_stopwords_missing_from_the_french_list_are_ignored(api_client, word):
    found = publish(title="Chaussures femme")

    assert ids(api_client, q=f"chaussures {word}") == [found.pk]
    assert ids(api_client, q=word) == []


def test_a_far_listing_does_not_hide_a_near_one(api_client):
    near = publish(shop=shop(north=0.001), title="Sac en cuir")
    publish(shop=shop(north=2.0), title="Sac en cuir des ateliers")

    found = ids(api_client, q="sac des cuir", lat=LAT, lng=LNG, radius_km=5)

    assert found == [near.pk]


def test_a_new_listing_between_two_pages_does_not_lose_the_rest(api_client):
    bags = {publish(title=f"Sac en cuir {n}").pk for n in range(4)}
    first = search(api_client, q="sac cuir mais", limit=2).json()
    publish(title="Sac cuir mais")

    second = api_client.get(first["next"]).json()

    assert {row["id"] for row in first["results"] + second["results"]} >= bags
