"""API de la vitrine : création, lecture, modification, activation, photos (BE-020)."""

import pytest

from apps.shops import services
from apps.shops.models import Shop

from .helpers import (
    OTHER_PHONE,
    PHOTO_KEY,
    SHOPS_URL,
    client_for,
    make_pro,
    make_refs,
    shop_url,
    valid_payload,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def refs():
    return make_refs()


def create(client, refs, **overrides):
    return client.post(SHOPS_URL, valid_payload(refs, **overrides), format="json")


def err(response, field):
    assert response.status_code == 400, response.content
    body = response.json()
    assert body["code"] == "validation_error"
    assert field in body["details"], body
    return body


# ------------------------------------------------------------------ création
def test_create_shop(refs):
    owner = make_pro()
    response = create(client_for(owner), refs)
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["name"] == "Atelier Mariama"
    assert body["status"] == "phone_verified"
    assert body["trades"] == ["couture"]
    assert body["quartier"] == {"code": "almamya", "name": "Almamya"}
    assert body["commune"] == {"code": "kaloum", "name": "Kaloum"}
    assert body["location"] == {"lat": 9.5092, "lng": -13.7122}
    assert body["phone"] == "+224622123456"
    assert body["whatsapp_url"] == "https://wa.me/224622123456"
    assert body["photos"] == []
    assert body["opening_hours"]["mon"] == [["08:00", "18:00"]]
    shop = Shop.objects.get(pk=body["id"])
    assert shop.owner == owner
    assert shop.location.srid == 4326


def test_create_minimal_shop(refs):
    response = client_for(make_pro()).post(SHOPS_URL, {"name": "Atelier"}, format="json")
    assert response.status_code == 201
    assert response.json()["whatsapp_url"] is None


def test_create_requires_authentication(refs):
    assert client_for(None).post(SHOPS_URL, valid_payload(refs), format="json").status_code == 401


def test_create_refused_for_an_ambassador(refs):
    response = create(client_for(make_pro(role="ambassador")), refs)
    assert response.status_code == 403
    assert response.json()["code"] == "not_professional"


def test_second_shop_refused(refs):
    client = client_for(make_pro())
    assert create(client, refs).status_code == 201
    response = create(client, refs)
    assert response.status_code == 409
    assert response.json()["code"] == "shop_exists"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("name", ""),
        ("name", "x" * 101),
        ("name", 12),
        ("trades", ["inconnu"]),
        ("trades", "couture"),
        ("quartier", "inconnu"),
        ("phone", "123"),
        ("phone", "+33612345678"),
        ("whatsapp", "https://evil.example/x"),
        ("whatsapp", "abc"),
        ("location", {"lat": 48.85, "lng": 2.35}),
        ("location", {"lat": 9.5}),
        ("location", {"lat": "x", "lng": -13.7}),
        ("location", {"lat": 9.5, "lng": -13.7, "extra": 1}),
        ("opening_hours", {"funday": [["08:00", "18:00"]]}),
        ("opening_hours", {"mon": [["18:00", "08:00"]]}),
        ("opening_hours", {"mon": [["8h", "18h"]]}),
        ("opening_hours", {"mon": [["08:00", "25:00"]]}),
        ("opening_hours", {"mon": "08:00-18:00"}),
        ("opening_hours", {"mon": [["08:00", "12:00"], ["11:00", "18:00"]]}),
    ],
)
def test_create_rejects_invalid_input(refs, field, value):
    err(create(client_for(make_pro()), refs, **{field: value}), field)
    assert Shop.objects.count() == 0


def test_inactive_reference_is_rejected(refs):
    refs["trade"].is_active = False
    refs["trade"].save()
    err(create(client_for(make_pro()), refs), "trades")


def test_status_and_owner_cannot_be_set_at_creation(refs):
    owner = make_pro()
    err(create(client_for(owner), refs, status="active"), "status")
    err(create(client_for(owner), refs, owner=999), "owner")
    assert Shop.objects.count() == 0


def test_whatsapp_link_is_built_server_side(refs):
    response = create(client_for(make_pro()), refs, whatsapp="00224 622 12 34 56")
    assert response.json()["whatsapp_url"] == "https://wa.me/224622123456"


# ------------------------------------------------------------------ lecture
def test_owner_reads_own_shop_and_mine(refs):
    owner = make_pro()
    client = client_for(owner)
    shop_id = create(client, refs).json()["id"]
    assert client.get(shop_url(shop_id)).status_code == 200
    mine = client.get(f"{SHOPS_URL}mine/")
    assert mine.status_code == 200
    assert mine.json()["id"] == shop_id


def test_mine_404_without_shop():
    assert client_for(make_pro()).get(f"{SHOPS_URL}mine/").status_code == 404


def test_non_active_shop_is_hidden_from_others(refs):
    shop_id = create(client_for(make_pro()), refs).json()["id"]
    assert client_for(make_pro(OTHER_PHONE)).get(shop_url(shop_id)).status_code == 404
    assert client_for(None).get(shop_url(shop_id)).status_code == 404


def test_active_shop_is_public_without_owner_data(refs):
    owner = make_pro()
    client = client_for(owner)
    shop_id = create(client, refs).json()["id"]
    client.post(
        shop_url(shop_id, "photos/"), {"key": PHOTO_KEY.format(shop_id=shop_id)}, format="json"
    )
    assert client.post(shop_url(shop_id, "activate/")).status_code == 200
    public = client_for(None).get(shop_url(shop_id))
    assert public.status_code == 200
    body = public.json()
    assert body["status"] == "active"
    assert "owner" not in body
    assert "marketing_consent" not in str(body)


def test_get_does_not_do_n_plus_one(refs, django_assert_num_queries):
    owner = make_pro()
    shop = services.create_shop(
        owner, name="A", trades=[refs["trade"], refs["other_trade"]], quartier=refs["quartier"]
    )
    for i in range(3):
        services.add_photo(owner, shop, f"shops/{shop.pk}/p{i}.jpg")
    client = client_for(owner)
    with django_assert_num_queries(3):
        assert client.get(shop_url(shop.pk)).status_code == 200


# ------------------------------------------------------------------ modification
def test_owner_patches_partially(refs):
    client = client_for(make_pro())
    shop_id = create(client, refs).json()["id"]
    response = client.patch(shop_url(shop_id), {"name": "Nouveau nom"}, format="json")
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Nouveau nom"
    assert body["quartier"]["code"] == "almamya"  # inchangé
    assert body["trades"] == ["couture"]


def test_patch_changes_quartier_trades_and_location(refs):
    client = client_for(make_pro())
    shop_id = create(client, refs).json()["id"]
    response = client.patch(
        shop_url(shop_id),
        {
            "quartier": "boulbinet",
            "trades": ["menuiserie", "couture"],
            "location": {"lat": 9.52, "lng": -13.70},
            "whatsapp": None,
        },
        format="json",
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["quartier"]["code"] == "boulbinet"
    assert sorted(body["trades"]) == ["couture", "menuiserie"]
    assert body["location"] == {"lat": 9.52, "lng": -13.7}
    assert body["whatsapp_url"] is None


def test_patch_of_an_unpublished_shop_by_another_user_is_404(refs):
    owner_client = client_for(make_pro())
    shop_id = create(owner_client, refs).json()["id"]
    other = client_for(make_pro(OTHER_PHONE))
    response = other.patch(shop_url(shop_id), {"name": "Piraté"}, format="json")
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"
    assert Shop.objects.get(pk=shop_id).name == "Atelier Mariama"


def test_patch_by_another_professional_even_active_is_403(refs):
    owner = make_pro()
    shop = services.create_shop(owner, name="A", trades=[refs["trade"]], quartier=refs["quartier"])
    services.add_photo(owner, shop, f"shops/{shop.pk}/f.jpg")
    services.activate_shop(owner, shop)
    response = client_for(make_pro(OTHER_PHONE)).patch(
        shop_url(shop.pk), {"name": "Piraté"}, format="json"
    )
    assert response.status_code == 403


def test_patch_unauthenticated_is_401(refs):
    shop_id = create(client_for(make_pro()), refs).json()["id"]
    assert (
        client_for(None).patch(shop_url(shop_id), {"name": "x"}, format="json").status_code == 401
    )


def test_patch_unknown_shop_is_404():
    assert (
        client_for(make_pro()).patch(shop_url(999), {"name": "x"}, format="json").status_code == 404
    )


@pytest.mark.parametrize(
    "body",
    [{"status": "active"}, {"owner": 1}, {"id": 5}, {"activated_at": "2026-01-01T00:00:00Z"}],
)
def test_patch_refuses_read_only_fields(refs, body):
    client = client_for(make_pro())
    shop_id = create(client, refs).json()["id"]
    response = client.patch(shop_url(shop_id), body, format="json")
    assert response.status_code == 400
    assert Shop.objects.get(pk=shop_id).status == "phone_verified"


def test_patch_cannot_blank_name_of_active_shop(refs):
    owner = make_pro()
    client = client_for(owner)
    shop_id = create(client, refs).json()["id"]
    client.post(
        shop_url(shop_id, "photos/"), {"key": PHOTO_KEY.format(shop_id=shop_id)}, format="json"
    )
    client.post(shop_url(shop_id, "activate/"))
    response = client.patch(shop_url(shop_id), {"trades": []}, format="json")
    assert response.status_code == 422
    assert response.json()["code"] == "shop_incomplete"


# ------------------------------------------------------------------ activation
def test_activate_flow(refs):
    client = client_for(make_pro())
    shop_id = create(client, refs).json()["id"]
    refused = client.post(shop_url(shop_id, "activate/"))
    assert refused.status_code == 422
    assert refused.json()["code"] == "shop_incomplete"
    assert refused.json()["details"]["missing"] == ["photo"]
    photo = client.post(
        shop_url(shop_id, "photos/"), {"key": PHOTO_KEY.format(shop_id=shop_id)}, format="json"
    )
    assert photo.status_code == 201
    ok = client.post(shop_url(shop_id, "activate/"))
    assert ok.status_code == 200
    assert ok.json()["status"] == "active"


def test_activate_twice_is_a_conflict(refs):
    client = client_for(make_pro())
    shop_id = create(client, refs).json()["id"]
    client.post(
        shop_url(shop_id, "photos/"), {"key": PHOTO_KEY.format(shop_id=shop_id)}, format="json"
    )
    assert client.post(shop_url(shop_id, "activate/")).status_code == 200
    again = client.post(shop_url(shop_id, "activate/"))
    assert again.status_code == 409
    assert again.json()["code"] == "invalid_transition"


def test_activate_from_registered_is_a_conflict(refs):
    owner = make_pro(verified=False)
    client = client_for(owner)
    shop_id = create(client, refs).json()["id"]
    assert Shop.objects.get(pk=shop_id).status == "registered"
    client.post(
        shop_url(shop_id, "photos/"), {"key": PHOTO_KEY.format(shop_id=shop_id)}, format="json"
    )
    response = client.post(shop_url(shop_id, "activate/"))
    assert response.status_code == 409
    assert response.json()["code"] == "invalid_transition"


def test_activate_by_another_user_is_404_and_anonymous_401(refs):
    shop_id = create(client_for(make_pro()), refs).json()["id"]
    assert client_for(make_pro(OTHER_PHONE)).post(shop_url(shop_id, "activate/")).status_code == 404
    assert client_for(None).post(shop_url(shop_id, "activate/")).status_code == 401


# ------------------------------------------------------------------ photos
def test_photo_key_must_belong_to_the_shop(refs):
    client = client_for(make_pro())
    shop_id = create(client, refs).json()["id"]
    for key in [
        "shops/9999/a.jpg",
        "https://evil.example/a.jpg",
        f"shops/{shop_id}/../../etc/passwd",
        f"shops/{shop_id}/a.exe",
        "",
    ]:
        err(client.post(shop_url(shop_id, "photos/"), {"key": key}, format="json"), "key")


def test_photo_add_and_remove(refs):
    client = client_for(make_pro())
    shop_id = create(client, refs).json()["id"]
    added = client.post(
        shop_url(shop_id, "photos/"), {"key": PHOTO_KEY.format(shop_id=shop_id)}, format="json"
    )
    assert added.status_code == 201
    photo_id = added.json()["id"]
    assert client.get(shop_url(shop_id)).json()["photos"][0]["id"] == photo_id
    assert client.delete(shop_url(shop_id, f"photos/{photo_id}/")).status_code == 204
    assert client.delete(shop_url(shop_id, f"photos/{photo_id}/")).status_code == 404


def test_photos_of_an_unpublished_shop_by_another_user_are_404(refs):
    shop_id = create(client_for(make_pro()), refs).json()["id"]
    other = client_for(make_pro(OTHER_PHONE))
    key = PHOTO_KEY.format(shop_id=shop_id)
    assert other.post(shop_url(shop_id, "photos/"), {"key": key}, format="json").status_code == 404
    assert other.delete(shop_url(shop_id, "photos/1/")).status_code == 404


def test_remove_last_photo_of_active_shop_refused(refs):
    client = client_for(make_pro())
    shop_id = create(client, refs).json()["id"]
    photo = client.post(
        shop_url(shop_id, "photos/"), {"key": PHOTO_KEY.format(shop_id=shop_id)}, format="json"
    ).json()
    client.post(shop_url(shop_id, "activate/"))
    response = client.delete(shop_url(shop_id, f"photos/{photo['id']}/"))
    assert response.status_code == 422
    assert response.json()["code"] == "shop_incomplete"


def test_photo_limit_returns_400(refs):
    client = client_for(make_pro())
    shop_id = create(client, refs).json()["id"]
    for i in range(services.MAX_PHOTOS):
        assert (
            client.post(
                shop_url(shop_id, "photos/"), {"key": f"shops/{shop_id}/p{i}.jpg"}, format="json"
            ).status_code
            == 201
        )
    response = client.post(
        shop_url(shop_id, "photos/"), {"key": f"shops/{shop_id}/z.jpg"}, format="json"
    )
    assert response.status_code == 400
    assert response.json()["code"] == "photo_limit"


def test_real_login_session_can_create_shop(refs, api_client, sms_outbox):
    from apps.accounts.models import User
    from apps.accounts.tests.session_helpers import bearer, login

    tokens = login(api_client, sms_outbox)
    User.objects.update(role="pro")
    response = api_client.post(
        SHOPS_URL, valid_payload(refs), format="json", **bearer(tokens["access"])
    )
    assert response.status_code == 201
    assert response.json()["status"] == "phone_verified"
