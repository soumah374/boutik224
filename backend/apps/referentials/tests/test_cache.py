import pytest
from django.apps import apps

COMMUNES_URL = "/api/v1/ref/communes/"
CATEGORIES_URL = "/api/v1/ref/categories/"
TRADES_URL = "/api/v1/ref/trades/"


@pytest.mark.parametrize(
    ("url", "queries"), [(COMMUNES_URL, 2), (CATEGORIES_URL, 1), (TRADES_URL, 1)]
)
def test_first_call_hits_db_second_is_served_from_cache(
    api_client, loaded, django_assert_num_queries, url, queries
):
    with django_assert_num_queries(queries):  # communes : liste + quartiers préchargés
        first = api_client.get(url)
    with django_assert_num_queries(0):
        second = api_client.get(url)
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()


def test_etag_request_on_warm_cache_makes_no_query(
    api_client, loaded, django_assert_num_queries
):
    etag = api_client.get(TRADES_URL)["ETag"]
    with django_assert_num_queries(0):
        assert api_client.get(TRADES_URL, HTTP_IF_NONE_MATCH=etag).status_code == 304


def test_lists_are_cached_independently(api_client, loaded, django_assert_num_queries):
    api_client.get(TRADES_URL)
    with django_assert_num_queries(1):
        api_client.get(CATEGORIES_URL)


def test_modifying_a_trade_invalidates_the_trades_list(api_client, loaded):
    api_client.get(TRADES_URL)
    apps.get_model("referentials", "Trade").objects.get(code="couture").save()
    # save() seul : le contenu ne change pas mais le cache doit être reconstruit
    # (visible par le nombre de requêtes) ; puis un vrai changement est reflété.
    trade = apps.get_model("referentials", "Trade").objects.get(code="couture")
    trade.name = "Couture et stylisme"
    trade.save()
    names = {t["code"]: t["name"] for t in api_client.get(TRADES_URL).json()}
    assert names["couture"] == "Couture et stylisme"


def test_save_triggers_a_rebuild_on_next_call(api_client, loaded, django_assert_num_queries):
    api_client.get(TRADES_URL)
    apps.get_model("referentials", "Trade").objects.get(code="couture").save()
    with django_assert_num_queries(1):
        api_client.get(TRADES_URL)


def test_deleting_a_trade_invalidates_the_trades_list(api_client, loaded):
    api_client.get(TRADES_URL)
    apps.get_model("referentials", "Trade").objects.get(code="couture").delete()
    assert "couture" not in [t["code"] for t in api_client.get(TRADES_URL).json()]


def test_modifying_a_quartier_invalidates_communes_only(
    api_client, loaded, django_assert_num_queries
):
    api_client.get(COMMUNES_URL)
    api_client.get(TRADES_URL)
    quartier = apps.get_model("referentials", "Quartier").objects.get(code="kaloum-almamya")
    quartier.name = "Almamya (renommé)"
    quartier.save()
    with django_assert_num_queries(0):
        api_client.get(TRADES_URL)
    data = api_client.get(COMMUNES_URL).json()
    assert "Almamya (renommé)" in [q["name"] for q in data[0]["quartiers"]]


def test_modifying_a_category_invalidates_categories(api_client, loaded):
    api_client.get(CATEGORIES_URL)
    category = apps.get_model("referentials", "Category").objects.get(code="alimentation")
    category.name = "Alimentation générale"
    category.save()
    assert api_client.get(CATEGORIES_URL).json()[0]["name"] == "Alimentation générale"


def test_etag_changes_when_content_changes(api_client, loaded):
    before = api_client.get(TRADES_URL)["ETag"]
    trade = apps.get_model("referentials", "Trade").objects.get(code="couture")
    trade.name = "Couture et stylisme"
    trade.save()
    assert api_client.get(TRADES_URL)["ETag"] != before


def test_cache_ttl_comes_from_settings(api_client, loaded, settings):
    settings.REFERENTIALS_CACHE_TTL = 120
    assert "max-age=120" in api_client.get(TRADES_URL)["Cache-Control"]
