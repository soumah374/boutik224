"""BE-068 (M3) : une fiche de l'admin ouverte avant un changement de rôle ne l'écrase pas.

Le formulaire renvoyé est celui qui a été affiché, champs cachés compris, comme un navigateur.
"""

from html.parser import HTMLParser
from typing import Any

import pytest

from apps.accounts import team_services
from apps.accounts.models import User
from apps.core.models import AuditEntry
from apps.shops import services as shop_services

from .factories import UserFactory
from .test_admin_guards import actions, fresh, logged, open_device, team_user, url

pytestmark = pytest.mark.django_db

CHANGED_SINCE = "a changé depuis"


class _Form(HTMLParser):
    """Valeurs que le navigateur enverrait pour le formulaire du compte."""

    def __init__(self) -> None:
        super().__init__()
        self.data: dict[str, Any] = {}
        self.inside = False
        self.select = ""
        self.multiple = False
        self.textarea = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        got = dict(attrs)
        name = got.get("name") or ""
        if tag == "form":
            self.inside = got.get("id") == "user_form"
        if not self.inside:
            return
        kind = got.get("type", "text")
        if tag == "input" and name and kind not in ("submit", "button", "file"):
            if kind not in ("checkbox", "radio") or "checked" in got:
                self.data[name] = got.get("value") or ("on" if kind == "checkbox" else "")
        elif tag == "select":
            self.select, self.multiple = name, "multiple" in got
        elif tag == "option" and self.select and "selected" in got:
            value = got.get("value") or ""
            if self.multiple:  # le navigateur envoie toutes les valeurs choisies
                self.data.setdefault(self.select, []).append(value)
            else:
                self.data[self.select] = value
        elif tag == "textarea":
            self.textarea = name
            self.data[name] = ""

    def handle_data(self, data: str) -> None:
        if self.textarea:
            self.data[self.textarea] += data.strip()

    def handle_endtag(self, tag: str) -> None:
        if tag == "form":
            self.inside = False
        elif tag == "select":
            self.select = ""
        elif tag == "textarea":
            self.textarea = ""


def shown(response) -> dict[str, Any]:
    parser = _Form()
    parser.feed(response.content.decode())
    assert "role" in parser.data, "formulaire non lu"
    return parser.data


def opened(client, target) -> dict[str, Any]:
    return shown(client.get(url("change", target.pk)))


def save(client, target, page: dict[str, Any], **changes):
    return client.post(url("change", target.pk), {**page, **changes})


def become_pro(user) -> None:
    shop_services.create_shop(fresh(user), name="Atelier")


def test_a_stale_page_saved_for_another_field_leaves_the_new_role():
    target, client = UserFactory(verified=True), logged(team_user())
    device = open_device(target)
    page = opened(client, target)
    become_pro(target)

    response = save(client, target, page, full_name="Nom corrigé")

    assert response.status_code == 302, response.content
    after = fresh(target)
    assert (after.role, after.full_name) == ("pro", "Nom corrigé")
    device.refresh_from_db()
    assert device.revoked_at is None
    assert actions() == ["account.became_pro", "account.edited"]
    assert AuditEntry.objects.get(action="account.edited").details == {"fields": ["full_name"]}


def test_a_stale_page_saved_without_any_change_writes_nothing():
    target, client = UserFactory(verified=True), logged(team_user())
    page = opened(client, target)
    become_pro(target)

    assert save(client, target, page).status_code == 302
    assert fresh(target).role == "pro"
    assert actions() == ["account.became_pro"]


def test_a_stale_page_keeps_an_appointment_made_meanwhile():
    target, client = UserFactory(verified=True), logged(team_user())
    page = opened(client, target)
    team_services.set_team_role(team_user(), target.pk, User.Role.MODERATOR, reason="Arrivée")

    assert save(client, target, page, full_name="Nom").status_code == 302

    after = fresh(target)
    assert (after.role, after.is_staff) == ("moderator", True)


def test_changing_the_role_on_a_stale_page_is_refused():
    target, client = UserFactory(verified=True), logged(team_user())
    device = open_device(target)
    page = opened(client, target)
    become_pro(target)

    response = save(client, target, page, role="moderator", full_name="Nom", team_reason="Arrivée")

    assert response.status_code == 200
    assert CHANGED_SINCE in response.content.decode()
    after = fresh(target)
    assert (after.role, after.full_name, after.is_staff) == ("pro", "", False)
    device.refresh_from_db()
    assert device.revoked_at is None
    assert actions() == ["account.became_pro"]
    # La page renvoyée telle quelle reste refusée : il faut la recharger.
    again = save(client, target, shown(response))
    assert again.status_code == 200 and fresh(target).role == "pro"


@pytest.mark.parametrize(("start", "chosen"), [("pro", "client"), ("client", "pro")])
def test_a_role_changed_on_a_fresh_page_is_applied(start, chosen):
    target, client = UserFactory(role=start, verified=True), logged(team_user())

    response = save(client, target, opened(client, target), role=chosen)

    assert response.status_code == 302, response.content
    assert fresh(target).role == chosen
    assert actions() == ["account.role_changed"]


def test_after_another_error_the_chosen_role_is_still_applied():
    target, client = UserFactory(verified=True), logged(team_user())
    refused = save(client, target, opened(client, target), role="moderator")
    assert refused.status_code == 200  # motif manquant

    response = save(client, target, shown(refused), team_reason="Arrivée")

    assert response.status_code == 302, response.content
    assert fresh(target).role == "moderator"


def test_a_stale_page_showing_a_role_no_longer_offered_still_saves():
    target, client = UserFactory(role=User.Role.AMBASSADOR, verified=True), logged(team_user())
    page = opened(client, target)
    team_services.set_public_role(team_user(), target.pk, User.Role.CLIENT, reason="x")

    response = save(client, target, page, full_name="Nom")

    assert response.status_code == 302, response.content
    assert (fresh(target).role, fresh(target).full_name) == ("client", "Nom")


def test_a_stale_page_of_a_member_removed_meanwhile_still_saves():
    """Le rôle affiché (modérateur) ne doit pas être validé contre les droits actuels."""
    target, client = team_user(User.Role.MODERATOR, perms=False), logged(team_user())
    page = opened(client, target)
    team_services.remove_from_team(team_user(), target.pk, reason="Départ")

    response = save(client, target, page, full_name="Nom")

    assert response.status_code == 302, response.content
    after = fresh(target)
    assert (after.role, after.is_staff, after.full_name) == ("client", False, "Nom")
