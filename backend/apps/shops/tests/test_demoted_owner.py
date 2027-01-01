"""BE-077 : un compte remis en client n'ajoute plus de contenu à sa galerie ni à ses photos ;
il peut toujours retirer et réordonner."""

import pytest

from apps.accounts import team_services
from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from apps.listings.tests.factories import ReadyMediaFactory
from apps.shops.models import ShopPhoto, ShopRealization

from .factories import ShopFactory
from .helpers import OTHER_PHONE, client_for, make_pro, shop_url

pytestmark = pytest.mark.django_db


def demoted_shop():
    """Vitrine avec deux réalisations, dont le propriétaire est remis en client par un
    administrateur ; le client HTTP garde la session d'avant."""
    shop = ShopFactory()
    client = client_for(shop.owner)
    ids = [add_realization(shop, client).json()["id"] for _ in range(2)]
    admin = UserFactory(role=User.Role.ADMIN, is_staff=True, verified=True)
    team_services.set_public_role(admin, shop.owner_id, User.Role.CLIENT, reason="Abus")
    return shop, client, ids


def add_realization(shop, client, caption="Table"):
    body = {"media_id": str(ReadyMediaFactory(owner=shop.owner).pk), "caption": caption}
    return client.post(shop_url(shop.pk, "realizations/"), body, format="json")


def add_photo(shop, client):
    body = {"media_id": str(ReadyMediaFactory(owner=shop.owner).pk)}
    return client.post(shop_url(shop.pk, "photos/"), body, format="json")


def edit_caption(shop, client, realization_id):
    url = shop_url(shop.pk, f"realizations/{realization_id}/")
    return client.patch(url, {"caption": "Nouvelle"}, format="json")


def assert_refused(response, message: str, reason: str = "removed_by_admin"):
    assert response.status_code == 403, response.content
    assert response.json() == {
        "code": "not_professional",
        "message": message,
        "details": {"reason": reason},
    }


def test_no_new_realization():
    shop, client, _ = demoted_shop()

    assert_refused(add_realization(shop, client), "Ce compte ne peut pas ajouter de réalisation.")
    assert ShopRealization.objects.filter(shop=shop).count() == 2


@pytest.mark.parametrize("known", [True, False])
def test_no_caption_change(known):
    shop, client, ids = demoted_shop()

    response = edit_caption(shop, client, ids[0] if known else 999_999)

    assert_refused(response, "Ce compte ne peut pas modifier de légende.")
    assert set(shop.realizations.values_list("caption", flat=True)) == {"Table"}


def test_no_new_photo_and_the_message_speaks_of_photos():
    shop, client, _ = demoted_shop()

    assert_refused(add_photo(shop, client), "Ce compte ne peut pas ajouter de photo.")
    assert not ShopPhoto.objects.filter(shop=shop).exists()


def test_removing_and_reordering_the_gallery_stay_possible():
    shop, client, (a, b) = demoted_shop()
    order = shop_url(shop.pk, "realizations/order/")

    assert client.put(order, {"ids": [b, a]}, format="json").status_code == 200
    assert client.delete(shop_url(shop.pk, f"realizations/{a}/")).status_code == 204


@pytest.mark.parametrize(
    ("role", "reason"),
    [(User.Role.AMBASSADOR, "ambassador"), (User.Role.MODERATOR, "team"), ("client", "client")],
)
def test_the_reason_follows_the_account(role, reason):
    """Un client sans remise en client journalisée garde le motif « client »."""
    shop = ShopFactory()
    client = client_for(shop.owner)
    User.objects.filter(pk=shop.owner_id).update(role=role)

    assert_refused(
        add_realization(shop, client), "Ce compte ne peut pas ajouter de réalisation.", reason
    )


def test_a_third_party_client_learns_it_is_not_the_owner():
    shop, _, ids = demoted_shop()
    other = make_pro(OTHER_PHONE)
    User.objects.filter(pk=other.pk).update(role=User.Role.CLIENT)

    response = edit_caption(shop, client_for(other), ids[0])

    assert response.status_code == 404  # vitrine non publique : rien n'est révélé
