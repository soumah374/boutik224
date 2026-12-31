"""BE-067-b (revue QA, B1) : une valeur non touchée est reconnue comme telle après le passage par
le navigateur, et la fiche reste enregistrable quel que soit le nom stocké.

Le client de test renvoie les valeurs telles quelles ; `as_browser` les transforme comme le HTML
le prévoit.
"""

from typing import Any

import pytest

from apps.accounts import services, team_services
from apps.accounts.models import User

from .factories import UserFactory
from .test_admin_guards import actions, fresh, logged, team_user, url
from .test_admin_stale_role import opened

pytestmark = pytest.mark.django_db

TEXT_INPUTS = ("phone", "full_name", "team_reason")


def as_browser(page: dict[str, Any]) -> dict[str, Any]:
    """La lecture du document change CRLF et CR en LF ; un champ texte retire les retours à la
    ligne de sa valeur ; l'envoi change tout LF restant (champs cachés compris) en CRLF."""
    sent = {}
    for key, value in page.items():
        if isinstance(value, str):
            value = value.replace("\r\n", "\n").replace("\r", "\n")
            if key in TEXT_INPUTS:
                value = value.replace("\n", "")
            value = value.replace("\n", "\r\n")
        sent[key] = value
    return sent


# Noms que la base peut déjà contenir : écrits par l'API avant qu'elle ne les nettoie.
STORED_NAMES = [
    "Mariama\nDiallo",
    "Mariama\rDiallo",
    "Mariama\r\nDiallo",
    "Mariama\n\nDiallo",
    "\nMariama\r",
    "Mariama \n",
    "\n",
    "  Mariama  ",
    "Mariama\tDiallo",
    "Mariama\x0bDiallo\x1f",
    "\x0cMariama\x85",
    "Mariama\x01\x7f\x9fDiallo",
    "Mariama\u2028Diallo\u2029",
    "\u3000\xa0Mariama\ufeff",
    "Fode\u0301 Sylla",
    "😀" * 100,
    "a" * 99 + "\n",
    '<"Mariama">&amp;',
]


def stored(name: str):
    target = UserFactory(verified=True)
    services.update_profile(fresh(target), {"full_name": name})
    return target


def send(client, target, **changes):
    page = {**as_browser(opened(client, target)), **changes}
    return client.post(
        url("change", target.pk), {key: value for key, value in page.items() if value is not None}
    )


@pytest.mark.parametrize("name", STORED_NAMES, ids=ascii)
def test_an_untouched_page_saves_and_keeps_the_stored_name(name):
    target, client = stored(name), logged(team_user())

    response = send(client, target)

    assert response.status_code == 302, response.content.decode()
    assert fresh(target).full_name == name
    assert actions() == []


@pytest.mark.parametrize("name", STORED_NAMES, ids=ascii)
def test_any_stored_name_leaves_the_account_suspendable(name):
    target, client = stored(name), logged(team_user())

    response = send(client, target, is_active=None, team_reason="Fraude.")

    assert response.status_code == 302, response.content.decode()
    assert (fresh(target).is_active, fresh(target).full_name) == (False, name)
    assert actions() == ["account.suspended"]


@pytest.mark.parametrize("name", ["Mariama\nDiallo", "  Mariama  ", "Mariama\x0bDiallo"], ids=ascii)
def test_any_stored_name_can_be_corrected(name):
    target, client = stored(name), logged(team_user())

    response = send(client, target, full_name="Nom propre")

    assert response.status_code == 302, response.content.decode()
    assert fresh(target).full_name == "Nom propre"


def test_a_stored_name_with_a_line_break_survives_a_redisplayed_page():
    target, client = stored("Mariama\nDiallo"), logged(team_user())
    refused = send(client, target, is_active=None)  # motif manquant
    assert refused.status_code == 200
    from .test_admin_stale_role import shown

    page = as_browser(shown(refused))

    response = client.post(url("change", target.pk), {**page, "team_reason": "Fraude."})

    assert response.status_code == 302, response.content.decode()
    assert (fresh(target).is_active, fresh(target).full_name) == (False, "Mariama\nDiallo")


# ------------------------------------------------- champ retiré de la fiche entre-temps (m1)
@pytest.mark.parametrize("field", ["full_name", "phone", "is_active"])
def test_typing_on_a_page_of_an_account_deleted_meanwhile_is_refused(field):
    target, client = UserFactory(verified=True, full_name="Mariama"), logged(team_user())
    page = opened(client, target)
    services.anonymize_account(fresh(target))
    typed = {"full_name": "Autre", "phone": "+224622000099", "is_active": None}[field]
    data = {**page, field: typed, "team_reason": "x"}

    response = client.post(
        url("change", target.pk), {key: value for key, value in data.items() if value is not None}
    )

    assert response.status_code == 200
    assert "Rechargez la fiche" in response.content.decode()
    assert fresh(target).full_name == ""


def test_choosing_a_group_on_a_page_of_a_member_removed_meanwhile_is_refused():
    from django.contrib.auth.models import Group

    member, client = team_user(User.Role.MODERATOR), logged(team_user())
    group = Group.objects.create(name="support")
    page = opened(client, member)
    team_services.remove_from_team(team_user(), member.pk, reason="Départ")

    response = client.post(url("change", member.pk), {**page, "groups": [str(group.pk)]})

    assert response.status_code == 200
    assert "Rechargez la fiche" in response.content.decode()
    assert not fresh(member).groups.exists()


# ------------------------------------------------------- compte supprimé : plus de saisie
def test_a_deleted_account_takes_no_personal_data_even_on_a_fresh_page():
    target, client = UserFactory(verified=True), logged(team_user())
    services.anonymize_account(fresh(target))
    page = client.get(url("change", target.pk))
    assert 'name="full_name"' not in page.content.decode()
    assert 'name="language"' not in page.content.decode()

    response = client.post(
        url("change", target.pk),
        {"full_name": "Mariama", "language": "fr", "phone": "+224622000099", "team_reason": "x"},
    )

    assert response.status_code == 302, response.content.decode()
    after = fresh(target)
    assert (after.full_name, after.phone, after.is_active) == ("", None, False)
    assert "account.edited" not in actions()
