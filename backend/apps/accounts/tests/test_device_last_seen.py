"""BE-013-b : la liste des appareils ne doit pas révéler quand un jeton a été renouvelé.

Qui détient un jeton volé et un access peut relire `GET /auth/devices/` en boucle : s'il voit
une rotation au moment où elle a lieu, il sait quand rejouer l'ancien jeton dans le délai de
grâce. La valeur exposée est donc arrondie à l'heure, et ne change pas avant que l'heure de
l'activité soit terminée et le plus long délai de grâce écoulé. La base garde l'instant exact.
"""

from datetime import UTC, datetime, timedelta

import pytest
from drf_spectacular.generators import SchemaGenerator
from freezegun import freeze_time

from apps.accounts import tokens
from apps.accounts.models import Device, User

from .otp_helpers import DEVICE, OTHER_DEVICE
from .session_helpers import list_devices, login, refresh

pytestmark = pytest.mark.django_db

T0 = datetime(2030, 1, 1, 10, 0, 0, 250000, tzinfo=UTC)
LOGIN = -7200  # 08:00:00.250
# 11:01:00 : l'heure de T0 est terminée et 60 s se sont écoulées
PUBLISHED_AT = 3659.75


def at(seconds: float):
    return freeze_time(T0 + timedelta(seconds=seconds))


def _device(device_id: str = DEVICE) -> Device:
    return Device.objects.get(device_id=device_id)


def _page(client, device_id: str = DEVICE):
    """Liste lue avec un access neuf, émis sans rien écrire en base."""
    access = tokens.issue_tokens(User.objects.get(), _device(device_id)).access
    response = list_devices(client, access)
    assert response.status_code == 200
    return response


def _seen(client, device_id: str = DEVICE) -> str:
    items = _page(client).json()["results"]
    return next(item["last_seen_at"] for item in items if item["id"] == str(device_id))


def _login(client, sms_outbox, **kwargs) -> str:
    with at(LOGIN):
        return login(client, sms_outbox, **kwargs)["refresh"]


def _refresh(client, token: str, seconds: float) -> str:
    with at(seconds):
        response = refresh(client, token)
    assert response.status_code == 200
    return response.json()["refresh"]


def test_exposed_value_is_floored_to_the_hour_and_the_database_stays_exact(api_client, sms_outbox):
    _login(api_client, sms_outbox)
    with at(LOGIN + 5):
        assert _seen(api_client, DEVICE) == "2030-01-01T08:00:00Z"
    assert _device().last_seen_at == T0 + timedelta(seconds=LOGIN)


@pytest.mark.parametrize("seconds", [0, 900, 3599])
def test_a_rotation_does_not_change_the_listed_value(api_client, sms_outbox, seconds):
    r1 = _login(api_client, sms_outbox)
    with at(seconds):
        before = _seen(api_client)
    _refresh(api_client, r1, seconds)
    with at(seconds):
        assert _seen(api_client) == before == "2030-01-01T08:00:00Z"
    assert _device().last_seen_at == T0 + timedelta(seconds=seconds)


def test_a_replay_does_not_change_the_listed_value(api_client, sms_outbox):
    r1 = _login(api_client, sms_outbox)
    _refresh(api_client, r1, 3599)  # 10:59:59
    _refresh(api_client, r1, 3630)  # rejeu à 11:00:30
    with at(3630):
        assert _seen(api_client) == "2030-01-01T08:00:00Z"
    assert _device().last_seen_at == T0 + timedelta(seconds=3630)


def test_activity_is_shown_once_its_hour_and_the_longest_delay_are_over(api_client, sms_outbox):
    r1 = _login(api_client, sms_outbox)
    _refresh(api_client, r1, 0)
    with at(PUBLISHED_AT - 0.000001):
        assert _seen(api_client) == "2030-01-01T08:00:00Z"
    with at(PUBLISHED_AT):
        assert _seen(api_client) == "2030-01-01T10:00:00Z"


def test_regular_renewals_still_move_the_value_forward(api_client, sms_outbox):
    """Une rotation toutes les 15 min pendant 3 h : aucune n'est visible, la date avance."""
    token = _login(api_client, sms_outbox)
    for seconds in range(120, 120 + 3 * 3600 + 1, 900):
        with at(seconds):
            before = _seen(api_client)
        token = _refresh(api_client, token, seconds)
        with at(seconds):
            assert _seen(api_client) == before
    with at(120 + 3 * 3600):
        assert _seen(api_client) == "2030-01-01T12:00:00Z"


def test_renewal_in_the_first_minute_of_an_hour_delays_the_value_without_revealing_it(
    api_client, sms_outbox
):
    """Limite assumée : l'heure 10 n'était pas encore publiable, elle n'est jamais montrée."""
    token = _login(api_client, sms_outbox)
    token = _refresh(api_client, token, 0)
    _refresh(api_client, token, 3630)  # 11:00:30, l'heure 10 n'est publiable qu'à 11:01
    with at(PUBLISHED_AT):
        assert _seen(api_client) == "2030-01-01T08:00:00Z"
    with at(PUBLISHED_AT + 3600):
        assert _seen(api_client) == "2030-01-01T11:00:00Z"


def test_nothing_in_the_listing_reveals_a_rotation_or_a_replay(api_client, sms_outbox):
    """Corps entier (tous les champs, ordre, pagination) et en-têtes, avec deux appareils."""
    r1 = _login(api_client, sms_outbox)
    _login(api_client, sms_outbox, device_id=OTHER_DEVICE)

    def snapshot() -> tuple[bytes, dict[str, str]]:
        response = _page(api_client, OTHER_DEVICE)
        headers = {k: v for k, v in response.headers.items() if k != "X-Request-ID"}
        return response.content, headers

    with at(900):
        before = snapshot()
    _refresh(api_client, r1, 900)
    with at(900):
        assert snapshot() == before
    _refresh(api_client, r1, 900)  # rejeu
    with at(900):
        assert snapshot() == before


def test_a_new_login_is_shown_at_once(api_client, sms_outbox):
    _login(api_client, sms_outbox)
    with at(0):
        login(api_client, sms_outbox)
        assert _seen(api_client) == "2030-01-01T10:00:00Z"


def test_device_known_before_the_migration_does_not_reveal_its_rotation(api_client, sms_outbox):
    r1 = _login(api_client, sms_outbox)
    Device.objects.update(last_seen_published_at=None)
    with at(0):
        before = _seen(api_client)
    _refresh(api_client, r1, 0)
    with at(0):
        assert _seen(api_client) == before == "2030-01-01T08:00:00Z"


def test_recent_activity_without_published_value_falls_back_to_the_creation(api_client, sms_outbox):
    """Rotation faite par la version précédente pendant le déploiement : rien à republier."""
    _login(api_client, sms_outbox)
    Device.objects.update(last_seen_published_at=None, last_seen_at=T0)
    with at(10):
        assert _seen(api_client) == "2030-01-01T08:00:00Z"


def test_contract_says_the_last_seen_value_is_rounded():
    schema = SchemaGenerator().get_schema(request=None, public=True)
    operation = schema["paths"]["/api/v1/auth/devices/"]["get"]
    field = schema["components"]["schemas"]["Device"]["properties"]["last_seen_at"]
    assert "heure" in field["description"]
    assert field["format"] == "date-time"
    examples = operation["responses"]["200"]["content"]["application/json"]["examples"]
    values = [
        item["last_seen_at"]
        for example in examples.values()
        for item in example["value"]["results"]
    ]
    assert values
    assert all(value.endswith(":00:00Z") for value in values)
