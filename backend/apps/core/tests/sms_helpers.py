"""Constantes de test des fournisseurs SMS HTTP (valeurs factices, contrats hypothétiques)."""

import responses

AGG_BASE = "https://agg.example.test/api"
OP_BASE = "https://op.example.test/gw"
AGG_KEY = "agg-secret-key-0001-test"
OP_KEY = "op-secret-key-0002-test"
SENDER = "Boutik224"
TO = "+224622123456"
TEXT = "Boutik224 : votre code de vérification est 481516. Ne le partagez avec personne."
CODE = "481516"

AGG_SEND = f"{AGG_BASE}/v1/messages"
OP_SEND = f"{OP_BASE}/sms/outbound"


def agg_ok(message_id: str = "agg-1", status: str = "queued"):
    return responses.post(AGG_SEND, json={"id": message_id, "status": status}, status=200)


def op_ok(message_id: str = "op-1", state: str = "ACCEPTED"):
    return responses.post(OP_SEND, json={"messageId": message_id, "state": state}, status=200)
