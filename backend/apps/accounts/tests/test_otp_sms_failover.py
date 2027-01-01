"""OTP de bout en bout avec bascule SMS : critère d'acceptation BE-014 et absence de fuite."""

import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
import responses
from django.forms.models import model_to_dict

from apps.accounts.tests.otp_helpers import code_in, request_otp, stored_entry
from apps.core.models import SmsLog
from apps.core.redis_client import get_redis
from apps.core.tests.log_helpers import records_text, without_noise
from apps.core.tests.sms_helpers import AGG_KEY, AGG_SEND, OP_KEY, OP_SEND, op_ok

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("sms_http")]

PHONE_DIGITS = "622123456"


def sent_text(call) -> str:
    return json.loads(call.request.body)["message" if "op.example" in call.request.url else "text"]


def all_logged(caplog) -> str:
    return records_text(caplog.records)


def assert_clean(rendered: str, code: str) -> None:
    rendered = without_noise(rendered)
    for secret in (code, PHONE_DIGITS, AGG_KEY, OP_KEY, "votre code", "Ne le partagez"):
        assert secret not in rendered


@responses.activate
def test_primary_error_makes_the_otp_go_through_the_secondary(api_client, caplog):
    caplog.set_level(logging.DEBUG)
    responses.post(AGG_SEND, status=503)
    op_ok("op-otp-1")
    response = request_otp(api_client)
    assert response.status_code == 202
    assert [c.request.url for c in responses.calls] == [AGG_SEND, OP_SEND]
    text = sent_text(responses.calls[1])
    code = code_in(text)
    assert stored_entry()["hash"]

    log = SmsLog.objects.get()
    assert (log.purpose, log.provider, log.status) == ("otp", "operator", "queued")
    assert [a["outcome"] for a in log.attempts] == ["temporary_error", "success"]
    rendered_log = repr(model_to_dict(log)) + repr(SmsLog.objects.values().get())
    assert_clean(rendered_log, code)
    assert_clean(all_logged(caplog), code)
    assert_clean(response.content.decode(), code)


@responses.activate
def test_all_providers_failing_is_202_and_leaks_nothing(api_client, caplog):
    """BE-011-a : tous les essais d'envoi échouent en arrière-plan ; la réponse reste neutre."""
    caplog.set_level(logging.DEBUG)
    responses.post(AGG_SEND, status=500, body="boom +224622123456")
    responses.post(OP_SEND, status=502)
    response = request_otp(api_client)
    assert response.status_code == 202
    assert set(response.json()) == {"expires_in", "challenge_id"}
    # L'identifiant tiré au hasard peut contenir « 500 » ou « 502 » : lui seul est remplacé.
    challenge_id = response.json()["challenge_id"]
    rendered = response.content.decode().replace(challenge_id, "<challenge>").lower()
    for leak in ("aggregator", "operator", "agg.example", "502", "500", "boom"):
        assert leak not in rendered
    logs = list(SmsLog.objects.all())
    assert len(logs) == 3  # OTP_SMS_MAX_ATTEMPTS essais, chacun bascule sur les deux fournisseurs
    assert {(log.status, log.provider) for log in logs} == {("failed", "")}
    assert all(len(log.attempts) == 2 for log in logs)
    text_sent = sent_text(responses.calls[0])
    assert_clean(repr(list(SmsLog.objects.values())), code_in(text_sent))
    assert_clean(all_logged(caplog), code_in(text_sent))
    assert get_redis().keys("otp:code:*") == []


@responses.activate
def test_definitive_error_is_neither_retried_nor_sent_to_the_secondary(api_client):
    responses.post(AGG_SEND, status=400)
    op_ok()
    response = request_otp(api_client)
    assert response.status_code == 202
    assert len(responses.calls) == 1
    assert SmsLog.objects.get().status == "failed"


# ---- journalisation réelle de requests/urllib3 (serveur local en boucle, aucun réseau externe)


class _Handler(BaseHTTPRequestHandler):
    seen: list[dict] = []

    def do_POST(self):  # noqa: N802 - API http.server
        length = int(self.headers.get("Content-Length", 0))
        self.seen.append({"body": json.loads(self.rfile.read(length)), "path": self.path})
        self.send_response(503 if len(self.seen) == 1 else 200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(
            json.dumps({"messageId": "op-loop-1", "state": "SENT", "id": "x"}).encode()
        )

    def log_message(self, *args):
        pass


def test_real_http_stack_logs_neither_code_number_text_nor_key(
    api_client, settings, caplog, monkeypatch
):
    _Handler.seen = []
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        settings.DEBUG = True  # http en clair toléré en dev uniquement
        settings.SMS_PROVIDERS = ["aggregator", "operator"]
        settings.SMS_AGGREGATOR_BASE_URL = base + "/agg"
        settings.SMS_OPERATOR_BASE_URL = base + "/op"
        caplog.set_level(logging.DEBUG)
        logging.getLogger("urllib3").setLevel(logging.DEBUG)
        response = request_otp(api_client)
    finally:
        server.shutdown()
        server.server_close()
    assert response.status_code == 202
    assert len(_Handler.seen) == 2
    code = code_in(_Handler.seen[1]["body"]["message"])
    logged = all_logged(caplog)
    assert "urllib3" in " ".join(r.name for r in caplog.records)  # le niveau DEBUG est bien actif
    assert_clean(logged, code)
    assert_clean(repr(SmsLog.objects.values().get()), code)
