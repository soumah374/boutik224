"""API back-office des référentiels (BE-062, F-100) : droits, écritures, trace, cache."""

import pytest
from django.apps import apps
from django.core.cache import cache

from apps.accounts.models import User
from apps.accounts.tests.factories import ProUserFactory, UserFactory
from apps.backoffice import referential_services
from apps.backoffice.errors import SettingsForbiddenError
from apps.referentials.tests.factories import (
    CategoryFactory,
    CommuneFactory,
    QuartierFactory,
    TradeFactory,
)
from apps.trust.tests.helpers import client_for

from .referential_helpers import (
    BASE,
    FACTORIES,
    KINDS,
    act,
    create,
    delete,
    model,
    patch,
    staff,
    trace,
    url,
)

pytestmark = pytest.mark.django_db

POINT = {"lat": 9.55, "lng": -13.65}


@pytest.fixture
def admin():
    return staff()


def body_for(kind: str, code: str = "nouveau") -> dict:
    body: dict[str, object] = {"code": code, "name": "Nouveau"}
    if kind == "quartier":
        body["commune"] = CommuneFactory().code
    return body


def refused_users():
    return {
        "moderator": staff(User.Role.MODERATOR),
        "ambassador": UserFactory(role=User.Role.AMBASSADOR),
        "pro": ProUserFactory(),
        "client": UserFactory(),
        "disabled_admin": staff(is_active=False),
    }


def every_request(user, kind: str, code: str):
    client = client_for(user)
    return [
        client.get(url(kind)),
        client.get(url(kind, code)),
        client.post(url(kind), {"code": "intrus", "name": "Intrus"}, format="json"),
        client.patch(url(kind, code), {"name": "Intrus"}, format="json"),
        client.delete(url(kind, code)),
        client.post(url(kind, code, "deactivate")),
        client.post(url(kind, code, "reactivate")),
    ]


@pytest.mark.parametrize("kind", KINDS)
def test_only_an_administrator_reads_or_writes(kind):
    item = FACTORIES[kind](name="Intact")
    count = model(kind).objects.count()

    for label, user in refused_users().items():
        responses = every_request(user, kind, item.code)
        assert [r.status_code for r in responses] == [403] * 7, label
        assert {r.json()["code"] for r in responses} == {"permission_denied"}, label
    anonymous = every_request(None, kind, item.code)

    assert [r.status_code for r in anonymous] == [401] * 7
    item.refresh_from_db()
    assert (item.name, item.is_active) == ("Intact", True)
    assert model(kind).objects.count() == count
    assert client_for(staff(User.Role.MODERATOR)).get(f"{BASE}changes/").status_code == 403


@pytest.mark.parametrize("kind", KINDS)
def test_an_administrator_creates_reads_updates_and_deletes(admin, kind):
    response = create(admin, kind, **body_for(kind), position=4)

    assert response.status_code == 201, response.json()
    created = response.json()
    assert (created["code"], created["name"], created["position"]) == ("nouveau", "Nouveau", 4)
    assert created["is_active"] is True
    assert client_for(admin).get(url(kind, "nouveau")).json() == created

    response = patch(admin, kind, "nouveau", name="  Corrigé ")

    assert response.status_code == 200, response.json()
    assert response.json() == {**created, "name": "Corrigé"}

    assert delete(admin, kind, "nouveau").status_code == 204
    assert not model(kind).objects.filter(code="nouveau").exists()
    assert client_for(admin).get(url(kind, "nouveau")).status_code == 404


@pytest.mark.parametrize("kind", KINDS)
def test_every_write_is_traced_with_before_and_after(admin, kind):
    create(admin, kind, **body_for(kind))
    patch(admin, kind, "nouveau", name="Corrigé")
    act(admin, kind, "nouveau", "deactivate")
    act(admin, kind, "nouveau", "reactivate")
    delete(admin, kind, "nouveau")

    rows = trace()

    assert [(k, action, code) for k, action, code, _, _ in rows] == [
        (kind, action, "nouveau")
        for action in ("created", "updated", "deactivated", "reactivated", "deleted")
    ]
    (before_c, after_c), (before_u, after_u), (_, after_d), _, (before_x, after_x) = [
        row[3:] for row in rows
    ]
    assert before_c is None and after_c["name"] == "Nouveau"
    assert (before_u["name"], after_u["name"]) == ("Nouveau", "Corrigé")
    assert after_d["is_active"] is False
    assert before_x["name"] == "Corrigé" and after_x is None
    change = apps.get_model("backoffice", "ReferentialChange").objects.order_by("pk").first()
    assert change.author_id == admin.pk and change.created_at is not None


def test_the_trace_is_listed_filtered_and_cannot_be_altered(admin):
    create(admin, "trade", code="tissage", name="Tissage")
    create(admin, "commune", code="coyah", name="Coyah")

    rows = client_for(admin).get(f"{BASE}changes/").json()["results"]
    only = client_for(admin).get(f"{BASE}changes/", {"kind": "trade", "code": "tissage"}).json()

    assert [row["code"] for row in rows] == ["coyah", "tissage"]
    assert [row["code"] for row in only["results"]] == ["tissage"]
    assert only["results"][0]["author_id"] == admin.pk
    assert only["results"][0]["before"] is None
    change = apps.get_model("backoffice", "ReferentialChange").objects.first()
    with pytest.raises(TypeError):
        change.save()
    with pytest.raises(TypeError):
        change.delete()


@pytest.mark.parametrize("kind", KINDS)
def test_a_replayed_request_writes_no_trace(admin, kind):
    item = FACTORIES[kind](name="Déjà")

    assert patch(admin, kind, item.code, name="Déjà").status_code == 200
    assert act(admin, kind, item.code, "reactivate").status_code == 200
    act(admin, kind, item.code, "deactivate")
    assert act(admin, kind, item.code, "deactivate").status_code == 200

    assert [row[1] for row in trace()] == ["deactivated"]


@pytest.mark.parametrize("kind", KINDS)
def test_the_list_shows_inactive_items_and_filters_on_the_state(admin, kind):
    FACTORIES[kind](code="visible", position=2)
    FACTORIES[kind](code="masque", position=1, is_active=False)

    def codes(**params):
        return [r["code"] for r in client_for(admin).get(url(kind), params).json()["results"]]

    assert [c for c in codes() if c in ("visible", "masque")] == ["masque", "visible"]
    assert codes(is_active="false") == ["masque"]
    assert "masque" not in codes(is_active="true")
    assert client_for(admin).get(url(kind), {"is_active": "peut-être"}).status_code == 400


def test_quartiers_and_categories_filter_on_their_parent(admin):
    quartier = QuartierFactory()
    QuartierFactory()
    child = CategoryFactory(parent=CategoryFactory())
    CategoryFactory()

    by_commune = client_for(admin).get(url("quartier"), {"commune": quartier.commune.code})
    by_parent = client_for(admin).get(url("category"), {"parent": child.parent.code})

    assert [r["code"] for r in by_commune.json()["results"]] == [quartier.code]
    assert [r["code"] for r in by_parent.json()["results"]] == [child.code]


@pytest.mark.parametrize(("kind", "queries"), [(kind, 1) for kind in KINDS])
def test_lists_have_no_n_plus_one(admin, django_assert_num_queries, kind, queries):
    for _ in range(3):
        item = FACTORIES[kind]()
        if kind == "category":
            FACTORIES[kind](parent=item)

    with django_assert_num_queries(queries):
        assert client_for(admin).get(url(kind)).status_code == 200


@pytest.mark.parametrize("kind", KINDS)
def test_the_code_cannot_change_after_creation(admin, kind):
    item = FACTORIES[kind]()

    response = patch(admin, kind, item.code, code="autre")

    assert response.status_code == 400
    assert "code" in response.json()["details"]
    assert model(kind).objects.filter(code=item.code).exists()


@pytest.mark.parametrize("kind", KINDS)
def test_a_code_is_unique(admin, kind):
    FACTORIES[kind](code="pris")

    response = create(admin, kind, **body_for(kind, "pris"))

    assert (response.status_code, response.json()["code"]) == (409, "code_taken")
    assert trace() == []


@pytest.mark.parametrize(
    "fields",
    [
        {"code": "Majuscule"},
        {"code": "avec espace"},
        {"code": "accentué"},
        {"code": "a--b"},
        {"code": "x" * 61},
        {"code": ""},
        {"name": "   "},
        {"name": "x" * 101},
        {"name": "a\x00b"},
        {"name": "a\nb"},
        {"position": -1},
        {"position": 32_768},
        {"position": "1"},
        {"is_active": False},
        {"inconnu": 1},
    ],
)
def test_invalid_input_is_refused(admin, fields):
    response = create(admin, "trade", **{"code": "tissage", "name": "Tissage", **fields})

    assert response.status_code == 400, response.json()
    assert response.json()["code"] == "validation_error"
    assert set(fields) <= set(response.json()["details"])
    assert not model("trade").objects.exists()


@pytest.mark.parametrize("fields", [{"code": "c"}, {"name": "n"}])
def test_code_and_name_are_required(admin, fields):
    response = create(admin, "trade", **fields)

    assert response.status_code == 400


def test_the_active_flag_is_not_patched(admin):
    trade = TradeFactory()

    assert patch(admin, "trade", trade.code, is_active=False).status_code == 400


def test_synonyms_are_managed_for_trades_only(admin):
    response = create(admin, "trade", code="tissage", name="Tissage", synonyms="tisserand")

    assert response.json()["synonyms"] == "tisserand"
    assert patch(admin, "trade", "tissage", synonyms="").json()["synonyms"] == ""
    commune = CommuneFactory()
    assert patch(admin, "commune", commune.code, synonyms="x").status_code == 400


# ------------------------------------------------------------------ points géographiques
@pytest.mark.parametrize("kind", ["commune", "quartier"])
def test_a_centroid_is_stored_longitude_first_and_can_be_cleared(admin, kind):
    response = create(admin, kind, **body_for(kind), centroid=POINT)

    assert response.json()["centroid"] == POINT
    point = model(kind).objects.get(code="nouveau").centroid
    assert (point.x, point.y, point.srid) == (POINT["lng"], POINT["lat"], 4326)
    assert patch(admin, kind, "nouveau", centroid=None).json()["centroid"] is None


@pytest.mark.parametrize(
    "centroid",
    [
        {"lat": -13.65, "lng": 9.55},
        {"lat": 48.85, "lng": 2.35},
        {"lat": "9.55", "lng": -13.65},
        {"lat": True, "lng": -13.65},
        {"lat": 9.55},
        {"lat": 9.55, "lng": -13.65, "alt": 1},
        [9.55, -13.65],
    ],
)
def test_implausible_coordinates_are_refused(admin, centroid):
    response = create(admin, "commune", code="c", name="C", centroid=centroid)

    assert response.status_code == 400, response.json()
    assert "centroid" in response.json()["details"]


# ------------------------------------------------------------------ hiérarchies
def test_a_quartier_needs_a_known_active_commune(admin):
    inactive = CommuneFactory(is_active=False)

    missing = create(admin, "quartier", code="q", name="Q")
    unknown = create(admin, "quartier", code="q", name="Q", commune="nulle-part")
    refused = create(admin, "quartier", code="q", name="Q", commune=inactive.code)

    for response in (missing, unknown, refused):
        assert response.status_code == 400
        assert "commune" in response.json()["details"]
    assert not model("quartier").objects.exists()


def test_a_quartier_keeps_its_inactive_commune_or_moves_to_an_active_one(admin):
    old, new = CommuneFactory(is_active=False), CommuneFactory()
    quartier = QuartierFactory(commune=old)

    kept = patch(admin, "quartier", quartier.code, commune=old.code, name="Renommé")
    moved = patch(admin, "quartier", quartier.code, commune=new.code)
    back = patch(admin, "quartier", quartier.code, commune=old.code)

    assert (kept.status_code, moved.json()["commune"], back.status_code) == (200, new.code, 400)


def test_categories_have_two_levels_at_most(admin):
    root = CategoryFactory()
    child = CategoryFactory(parent=root)
    other = CategoryFactory()

    refusals = {
        "petit-fils": create(admin, "category", code="g", name="G", parent=child.code),
        "racine avec enfants": patch(admin, "category", root.code, parent=other.code),
        "cycle": patch(admin, "category", root.code, parent=child.code),
        "soi-même": patch(admin, "category", other.code, parent=other.code),
        "sous un enfant": patch(admin, "category", other.code, parent=child.code),
        "parent inconnu": patch(admin, "category", other.code, parent="nulle-part"),
    }

    for label, response in refusals.items():
        assert response.status_code == 400, label
        assert "parent" in response.json()["details"], label
    root.refresh_from_db(), other.refresh_from_db()
    assert root.parent is None and other.parent is None
    assert trace() == []


def test_a_category_moves_between_roots_and_back_to_root(admin):
    first, second = CategoryFactory(), CategoryFactory()
    child = CategoryFactory(parent=first)

    assert patch(admin, "category", child.code, parent=second.code).json()["parent"] == second.code
    assert patch(admin, "category", child.code, parent=None).json()["parent"] is None


def test_an_inactive_root_takes_no_new_child(admin):
    inactive = CategoryFactory(is_active=False)
    child = CategoryFactory(parent=inactive)

    refused = create(admin, "category", code="n", name="N", parent=inactive.code)
    kept = patch(admin, "category", child.code, parent=inactive.code, name="Renommée")

    assert (refused.status_code, kept.status_code) == (400, 200)


# ------------------------------------------------------------------ cache public
PUBLIC = {
    "commune": "/api/v1/ref/communes/",
    "quartier": "/api/v1/ref/communes/",
    "category": "/api/v1/ref/categories/",
    "trade": "/api/v1/ref/trades/",
}


@pytest.fixture
def _clean_cache():
    cache.clear()
    yield
    cache.clear()


def public_names(api_client, kind: str) -> list[str]:
    rows = api_client.get(PUBLIC[kind]).json()
    if kind == "quartier":
        rows = [q for commune in rows for q in commune["quartiers"]]
    return [row["name"] for row in rows]


@pytest.mark.usefixtures("_clean_cache")
@pytest.mark.parametrize("kind", KINDS)
def test_every_write_refreshes_the_public_list(
    api_client, admin, django_capture_on_commit_callbacks, kind
):
    commune = CommuneFactory(name="Hôte")
    body = {"code": "nouveau", "name": "Nouveau"}
    if kind == "quartier":
        body["commune"] = commune.code

    def after(write) -> list[str]:
        public_names(api_client, kind)  # cache chaud avant l'écriture
        with django_capture_on_commit_callbacks(execute=True):
            assert write().status_code < 300
        return public_names(api_client, kind)

    assert "Nouveau" in after(lambda: create(admin, kind, **body))
    assert "Corrigé" in after(lambda: patch(admin, kind, "nouveau", name="Corrigé"))
    assert "Corrigé" not in after(lambda: act(admin, kind, "nouveau", "deactivate"))
    assert "Corrigé" in after(lambda: act(admin, kind, "nouveau", "reactivate"))
    assert "Corrigé" not in after(lambda: delete(admin, kind, "nouveau"))


@pytest.mark.usefixtures("_clean_cache")
def test_the_cache_is_dropped_again_after_the_commit(admin, django_capture_on_commit_callbacks):
    trade = TradeFactory()

    with django_capture_on_commit_callbacks() as callbacks:
        patch(admin, "trade", trade.code, name="Corrigé")
        cache.set("ref:v1:trades", "relu avant le commit")
    for callback in callbacks:
        callback()

    assert cache.get("ref:v1:trades") is None


@pytest.mark.parametrize("kind", KINDS)
def test_an_unknown_code_is_not_found(admin, kind):
    client = client_for(admin)

    responses = [
        client.get(url(kind, "inconnu")),
        patch(admin, kind, "inconnu", name="X"),
        delete(admin, kind, "inconnu"),
        act(admin, kind, "inconnu", "deactivate"),
    ]

    assert [(r.status_code, r.json()["code"]) for r in responses] == [(404, "not_found")] * 4


def test_the_service_refuses_a_non_administrator_without_the_view():
    trade = TradeFactory()

    with pytest.raises(SettingsForbiddenError):
        referential_services.delete(staff(User.Role.MODERATOR), "trade", trade.code)

    assert model("trade").objects.filter(pk=trade.pk).exists()
