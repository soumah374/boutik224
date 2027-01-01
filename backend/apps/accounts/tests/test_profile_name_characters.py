"""BE-067-b (revue QA, B1) : `PATCH /me/` remplace les retours à la ligne et les autres
caractères de contrôle du nom par une espace, sans refuser la requête."""

import pytest

from apps.accounts.models import User

from .factories import UserFactory

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    ("sent", "kept"),
    [
        ("Mariama\nDiallo", "Mariama Diallo"),
        ("Mariama\rDiallo", "Mariama Diallo"),
        ("Mariama\r\nDiallo", "Mariama Diallo"),
        ("Mariama\tDiallo", "Mariama Diallo"),
        ("Mariama\x00\x0b\x1f\x7f\x85\x9fDiallo", "Mariama      Diallo"),
        ("Mariama\u2028\u2029Diallo", "Mariama  Diallo"),
        ("\x01Mariama\x02", "Mariama"),
        ("\x01\n\x02", ""),
        ("a" * 49 + "\r\n" + "b" * 50, "a" * 49 + " " + "b" * 50),
        ("Fode\u0301 👩\u200d👩 ߒ", "Fode\u0301 👩\u200d👩 ߒ"),
    ],
    ids=ascii,
)
def test_control_characters_of_a_name_become_spaces(api_client, sent, kept):
    user = UserFactory(verified=True)
    api_client.force_authenticate(user)

    response = api_client.patch("/api/v1/me/", {"full_name": sent}, format="json")

    assert response.status_code == 200, response.content
    assert response.json()["full_name"] == kept
    assert User.objects.get(pk=user.pk).full_name == kept


@pytest.mark.parametrize("value", [12, None, ["a\n"]])
def test_a_name_that_is_not_text_is_still_refused(api_client, value):
    api_client.force_authenticate(UserFactory(verified=True))

    assert api_client.patch("/api/v1/me/", {"full_name": value}, format="json").status_code == 400
