"""BE-013-b : la liste des appareils ne montre que la dernière CONNEXION par code.

Qui détient un jeton volé et un access peut relire `GET /auth/devices/` en boucle : tout ce que la
liste laisse deviner d'un renouvellement lui dit quand rejouer l'ancien jeton dans le délai de
grâce. La date exposée ne bouge donc jamais lors d'un renouvellement ou d'un rejeu. L'instant
exact de la dernière activité reste en base et n'est pas exposé.
"""

import itertools
from datetime import UTC, datetime, timedelta

import pytest
from drf_spectacular.generators import SchemaGenerator
from freezegun import freeze_time

from apps.accounts import services, tokens
from apps.accounts.models import Device, User

from .admin_otp_helpers import REASON, make_issuer
from .otp_helpers import DEVICE, OTHER_DEVICE, PHONE, issue_code, verify_otp, wrong_code
from .session_helpers import list_devices, login, logout, refresh

pytestmark = pytest.mark.django_db

T0 = datetime(2030, 1, 1, 10, 0, 0, 250000, tzinfo=UTC)
LOGIN = -7200  # 08:00:00.250
LOGIN_SHOWN = "2030-01-01T08:00:00.250000Z"
T0_SHOWN = "2030-01-01T10:00:00.250000Z"
_ips = itertools.count(1)


def at(seconds: float):
    return freeze_time(T0 + timedelta(seconds=seconds))


def _device(device_id: str = DEVICE) -> Device:
    return Device.objects.get(device_id=device_id)


def _page(client, device_id: str = DEVICE):
    """Liste lue avec un access neuf, émis sans rien écrire en base."""
    access = tokens.issue_tokens(User.objects.get(phone_hash__gt=""), _device(device_id)).access
    response = list_devices(client, access)
    assert response.status_code == 200
    return response


def _item(client, device_id: str = DEVICE) -> dict:
    items = _page(client, device_id).json()["results"]
    return next(item for item in items if item["id"] == device_id)


def _snapshot(client, device_id: str = DEVICE) -> tuple[bytes, dict[str, str]]:
    """Corps entier (tous les champs, ordre, pagination) et en-têtes."""
    response = _page(client, device_id)
    headers = {k: v for k, v in response.headers.items() if k != "X-Request-ID"}
    return response.content, headers


def _login(client, sms_outbox, seconds: float = LOGIN, **kwargs) -> dict:
    with at(seconds):
        return login(client, sms_outbox, **kwargs)


def _refresh(client, token: str, seconds: float) -> str:
    number = next(_ips)
    with at(seconds):
        response = refresh(client, token, ip=f"10.8.{number // 250}.{number % 250 + 1}")
    assert response.status_code == 200, response.content
    return response.json()["refresh"]


def _assert_shows_the_login(client, seconds: float) -> None:
    with at(seconds):
        item = _item(client)
    assert item["last_login_at"] == item["last_seen_at"] == LOGIN_SHOWN


# ------------------------------------------------------------------------ connexion
def test_the_login_date_is_shown_at_once_and_exactly(api_client, sms_outbox):
    _login(api_client, sms_outbox)
    _assert_shows_the_login(api_client, LOGIN)
    assert _device().last_login_at == _device().last_seen_at == T0 + timedelta(seconds=LOGIN)


@pytest.mark.parametrize("after", ["nothing", "logout"])
def test_a_new_login_by_code_moves_the_date(api_client, sms_outbox, after):
    first = _login(api_client, sms_outbox)
    if after == "logout":
        with at(LOGIN):
            assert logout(api_client, first["access"]).status_code == 204
    _login(api_client, sms_outbox, seconds=0)
    with at(0):
        item = _item(api_client)
    assert item["last_login_at"] == item["last_seen_at"] == T0_SHOWN


def test_a_login_with_a_code_relayed_by_the_staff_moves_the_date(api_client, sms_outbox):
    _login(api_client, sms_outbox)
    with at(0):
        code = services.issue_admin_otp(make_issuer(), PHONE, REASON).code
        assert verify_otp(api_client, code, challenge_id=None).status_code == 200
    assert _device().last_login_at == T0


@pytest.mark.parametrize("cause", ["wrong_code", "disabled_account"])
def test_a_refused_login_does_not_move_the_date(api_client, sms_outbox, cause):
    _login(api_client, sms_outbox)
    with at(0):
        code = issue_code(api_client, sms_outbox)
        if cause == "wrong_code":
            assert verify_otp(api_client, wrong_code(code)).status_code != 200
        else:
            User.objects.filter(phone_hash__gt="").update(is_active=False)
            assert verify_otp(api_client, code).status_code != 200
    assert _device().last_login_at == T0 + timedelta(seconds=LOGIN)


# --------------------------------------------------- renouvellements et rejeux
@pytest.mark.parametrize(
    "seconds", [0, 1, 30, 59, 60, 61, 899, 900, 3599, 3600, 3630, 3660, 86400, 29 * 86400]
)
def test_the_answer_does_not_change_after_a_rotation_or_a_replay(api_client, sms_outbox, seconds):
    r1 = _login(api_client, sms_outbox)["refresh"]
    _login(api_client, sms_outbox, device_id=OTHER_DEVICE)
    with at(seconds):
        before = _snapshot(api_client, OTHER_DEVICE)
    _refresh(api_client, r1, seconds)
    with at(seconds):
        assert _snapshot(api_client, OTHER_DEVICE) == before
    _refresh(api_client, r1, seconds)  # rejeu
    with at(seconds):
        assert _snapshot(api_client, OTHER_DEVICE) == before
    assert _device().last_seen_at == T0 + timedelta(seconds=seconds)
    assert _device().last_login_at == T0 + timedelta(seconds=LOGIN)


@pytest.mark.parametrize(
    ("first", "period", "count"),
    [
        (30, 3600, 48),  # chaque hh:00:30 pendant deux jours
        (0, 900, 96),  # access de 900 s, pendant un jour
        (3599, 1, 70),  # à cheval sur un changement d'heure
        (7, 6 * 3600 + 13, 100),  # toutes les heures de la journée
    ],
)
def test_many_rotations_never_change_the_answer(api_client, sms_outbox, first, period, count):
    token = _login(api_client, sms_outbox)["refresh"]
    with at(LOGIN):
        initial = _snapshot(api_client)
    for index in range(count):
        seconds = first + index * period
        previous, token = token, _refresh(api_client, token, seconds)
        _refresh(api_client, previous, seconds)  # rejeu
        with at(seconds):
            assert _snapshot(api_client) == initial
    _assert_shows_the_login(api_client, first + count * period)
    assert _device().last_seen_at == T0 + timedelta(seconds=first + (count - 1) * period)


# ------------------------------------------------- appareils antérieurs à la colonne
def test_an_unknown_login_date_falls_back_to_the_creation(api_client, sms_outbox):
    """Ligne antérieure à la migration, ou écrite par l'ancien code : NULL en base."""
    r1 = _login(api_client, sms_outbox)["refresh"]
    created_at = T0 - timedelta(days=40)
    Device.objects.update(last_login_at=None, created_at=created_at, last_seen_at=T0)
    with at(10):
        before = _snapshot(api_client)
        item = _item(api_client)
    assert item["last_login_at"] == item["last_seen_at"] == item["created_at"]
    assert datetime.fromisoformat(item["last_login_at"]) == created_at
    r2 = _refresh(api_client, r1, 900)
    _refresh(api_client, r1, 900)  # rejeu
    with at(900):
        assert _snapshot(api_client) == before
    assert r2 != r1
    assert _device().last_login_at is None  # aucun renouvellement n'invente une connexion


def test_a_login_fills_an_unknown_login_date(api_client, sms_outbox):
    _login(api_client, sms_outbox)
    Device.objects.update(last_login_at=None)
    _login(api_client, sms_outbox, seconds=0)
    assert _device().last_login_at == T0


def test_activity_written_by_the_previous_release_is_never_shown(api_client, sms_outbox):
    """Déploiement progressif : l'ancien code ne connaît que `last_seen_at`."""
    _login(api_client, sms_outbox)
    Device.objects.update(last_seen_at=T0)
    _assert_shows_the_login(api_client, 10)


# ------------------------------------------------------------------------ contrat
def test_contract_documents_the_login_date_and_deprecates_last_seen():
    schema = SchemaGenerator().get_schema(request=None, public=True)
    component = schema["components"]["schemas"]["Device"]
    login_field = component["properties"]["last_login_at"]
    legacy = component["properties"]["last_seen_at"]
    assert {"last_login_at", "last_seen_at"} <= set(component["required"])
    assert login_field["format"] == legacy["format"] == "date-time"
    assert "connexion par code" in login_field["description"]
    assert "last_login_at" in legacy["description"]
    assert legacy["deprecated"] is True
    assert "deprecated" not in login_field
    operation = schema["paths"]["/api/v1/auth/devices/"]["get"]
    examples = operation["responses"]["200"]["content"]["application/json"]["examples"]
    items = [item for example in examples.values() for item in example["value"]["results"]]
    assert items
    assert all(item["last_login_at"] == item["last_seen_at"] for item in items)
