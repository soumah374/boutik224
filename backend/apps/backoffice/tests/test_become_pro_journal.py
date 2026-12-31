"""BE-068 : le passage en professionnel dans le journal d'audit et le tableau de bord."""

import pytest

from apps.accounts import services as account_services
from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from apps.backoffice import dashboard_selectors
from apps.core.models import AuditEntry
from apps.shops import services as shop_services
from apps.trust.tests.helpers import client_for

pytestmark = pytest.mark.django_db

URL = "/api/v1/backoffice/journal/"


def boss():
    return UserFactory(role=User.Role.ADMIN, is_staff=True, verified=True, full_name="Aïssatou")


def become_pro():
    user = UserFactory(verified=True, full_name="Mariama Camara")
    shop_services.create_shop(user, name="Atelier")
    return user


def read(**params):
    response = client_for(boss()).get(URL, params)
    assert response.status_code == 200, response.content
    return response.json()["results"]


@pytest.mark.parametrize("by", ["actor", "target", "source"])
def test_the_change_is_listed_with_the_person_as_author_and_no_personal_data(by):
    user = become_pro()
    filters = {
        "actor": {"actor_id": user.pk},
        "target": {"target_type": "account", "target_id": str(user.pk)},
        "source": {"source": "audit"},
    }[by]

    [line] = read(**filters)

    assert line["action"] == "account.became_pro"
    assert line["actor"] == {"id": user.pk, "name": ""}
    assert (line["target_type"], line["target_id"]) == ("account", str(user.pk))
    assert line["details"] == {"from": "client", "to": "pro"}
    assert "Mariama" not in str(line)


def test_the_account_can_still_be_deleted_and_the_trace_remains():
    user = become_pro()

    account_services.anonymize_account(user)

    assert AuditEntry.objects.filter(action="account.became_pro", actor_id=user.pk).exists()
    assert read(actor_id=user.pk)[0]["actor"] == {"id": user.pk, "name": ""}


def test_the_dashboard_counts_the_account_once_as_professional():
    """BE-066 : inscriptions par rôle actuel ; un pro sans activité ne compte pas comme actif."""
    user = UserFactory(verified=True)
    before = dashboard_selectors.dashboard(7).period

    shop_services.create_shop(user, name="Atelier")
    after = dashboard_selectors.dashboard(7).period

    assert after.signups.total == before.signups.total
    assert after.signups.client == before.signups.client - 1
    assert after.signups.pro == before.signups.pro + 1
    assert (after.active_pros, after.retention) == (0, None)
