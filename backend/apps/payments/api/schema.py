"""Documentation OpenAPI des paiements (BE-045), tenue à part pour garder les vues minces."""

from typing import Any

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    inline_serializer,
)
from rest_framework import serializers as drf_serializers

from apps.core.api.schema_hooks import ERROR_REF, EXTRA_401_PREFIX

from . import serializers

TAG = "Paiements"
_ORDER_EXAMPLE = {
    "id": 12,
    "product": "listing_boost",
    "listing_id": 42,
    "duration_days": 7,
    "commune": {"code": "kaloum", "name": "Kaloum"},
    "amount": 1000,
    "currency": "GNF",
    "operator": "orange_money",
    "status": "created",
    "created_at": "2026-12-28T10:00:00Z",
    "expires_at": "2026-12-28T10:15:00Z",
    "paid_at": None,
    "boost_state": None,
    "activate_before": None,
}


def _error(description: str) -> OpenApiResponse:
    return OpenApiResponse(description=description, response={"$ref": ERROR_REF})


def _order_example(*status_codes: str) -> list[OpenApiExample]:
    return [
        OpenApiExample(
            "Commande", value=_ORDER_EXAMPLE, response_only=True, status_codes=list(status_codes)
        )
    ]


_NOT_FOUND = _error("Commande inconnue ou d'un autre compte (`not_found`).")

create = extend_schema(
    operation_id="payments_orders_create",
    tags=[TAG],
    summary="Créer une commande de paiement",
    description=(
        "Le montant est fixé par le serveur d'après le tarif en vigueur : tout champ non prévu "
        "(`amount` compris) est refusé. L'en-tête `Idempotency-Key` (UUID) est obligatoire : le "
        "rejouer avec la même demande renvoie la même commande (200). La commande expire 15 "
        "minutes après sa création. Le paiement se lance ensuite par "
        "`POST /payments/orders/{id}/pay/`. Une nouvelle commande est réservée aux comptes "
        "professionnels ; rejouer une clé déjà servie renvoie la commande existante."
    ),
    parameters=[
        OpenApiParameter(
            "Idempotency-Key",
            str,
            OpenApiParameter.HEADER,
            required=True,
            description="UUID généré par le client, un par intention de paiement.",
        )
    ],
    request=serializers.OrderCreateSerializer,
    responses={
        200: serializers.OrderSerializer,
        201: serializers.OrderSerializer,
        400: _error("Saisie invalide ou en-tête absent (`validation_error`)."),
        401: _error(f"{EXTRA_401_PREFIX}`account_deleted`, compte supprimé pendant la requête."),
        403: _error("Compte non professionnel (`not_professional`)."),
        404: _error("Annonce inconnue ou d'un autre compte (`not_found`)."),
        409: _error(
            "Annonce non boostable (`listing_not_boostable`), déjà boostée dans une autre "
            "commune (`boost_zone_conflict`, `details.commune`), aucun tarif "
            "(`price_unavailable`), clé déjà utilisée pour une autre demande "
            "(`idempotency_conflict`)."
        ),
        429: _error("Quota de commandes dépassé (`rate_limited`)."),
    },
    examples=[
        OpenApiExample(
            "Requête",
            value={
                "product": "listing_boost",
                "listing_id": 42,
                "duration_days": 7,
                "commune": "kaloum",
                "operator": "orange_money",
            },
            request_only=True,
        ),
        *_order_example("200", "201"),
    ],
)

mine = extend_schema(
    operation_id="payments_orders_list",
    tags=[TAG],
    summary="Mes commandes",
    description="De la plus récente à la plus ancienne, pagination par curseur.",
    parameters=[
        OpenApiParameter("cursor", str, description="Curseur de page."),
        OpenApiParameter("limit", int, description="Taille de page (20 par défaut, 100 au plus)."),
    ],
    responses={200: serializers.OrderSerializer(many=True), 401: _error("Non authentifié.")},
)

retrieve = extend_schema(
    operation_id="payments_orders_retrieve",
    tags=[TAG],
    summary="Détail d'une commande",
    responses={
        200: serializers.OrderSerializer,
        401: _error("Non authentifié."),
        404: _NOT_FOUND,
    },
    examples=_order_example("200"),
)

receipt = extend_schema(
    operation_id="payments_orders_receipt",
    tags=[TAG],
    summary="Reçu d'une commande payée",
    description="Données du reçu ; il reste disponible après un remboursement (`status`).",
    responses={
        200: serializers.ReceiptSerializer,
        401: _error("Non authentifié."),
        404: _NOT_FOUND,
        409: _error("Commande non payée (`receipt_unavailable`)."),
    },
    examples=[
        OpenApiExample(
            "Reçu",
            value={
                "receipt_number": "REC-2026-00000012",
                "order_id": 12,
                "product": "listing_boost",
                "listing_id": 42,
                "duration_days": 7,
                "amount": 1000,
                "currency": "GNF",
                "operator": "orange_money",
                "provider_reference": "TX-EXEMPLE",
                "status": "paid",
                "paid_at": "2026-12-28T10:03:00Z",
            },
            response_only=True,
            status_codes=["200"],
        )
    ],
)

pay = extend_schema(
    operation_id="payments_orders_pay",
    tags=[TAG],
    summary="Lancer le paiement d'une commande",
    description=(
        "Montant, références et adresses de retour sont fixés par le serveur. Ouvrir "
        "`payment_url` ; vide (MTN MoMo), le payeur valide la demande sur le téléphone de "
        "`payer_phone`. Rappeler la route ne lance pas de nouveau paiement. "
        "Sur `payment_initiation_unknown`, ne pas créer aussitôt une autre commande. Le retour "
        "du client ne vaut pas paiement : relire la commande jusqu'à `paid`. Lancer un paiement "
        "est réservé aux comptes professionnels ; un paiement déjà engagé va à son terme."
    ),
    request=serializers.PayRequestSerializer,
    responses={
        200: serializers.PaymentStartSerializer,
        400: _error("Numéro du payeur absent ou invalide (`validation_error`)."),
        401: _error("Non authentifié."),
        403: _error("Compte non professionnel, paiement non engagé (`not_professional`)."),
        404: _NOT_FOUND,
        409: _error("Commande expirée (`order_expired`) ou close (`order_not_payable`)."),
        502: _error(
            "Refus de l'opérateur, commande échouée (`payment_initiation_failed`), ou réponse "
            "inconnue (`payment_initiation_unknown`)."
        ),
        429: _error("Trop de demandes vers ce numéro (`rate_limited`)."),
        503: _error("Opérateur non configuré (`operator_unavailable`)."),
    },
    examples=[
        OpenApiExample(
            "Paiement lancé",
            value={**_ORDER_EXAMPLE, "status": "pending", "payment_url": "https://pay.example/p/1"},
            response_only=True,
            status_codes=["200"],
        )
    ],
)

_WEBHOOK: dict[str, Any] = dict(  # noqa: C408
    tags=[TAG],
    summary="Notification d'un opérateur (serveur à serveur)",
    description=(
        "Réservé à l'opérateur, jamais appelé par les applications. L'URL (notre référence) est "
        "fournie au lancement du paiement. Authentification par le `notif_token` du corps, ou "
        "par la référence aléatoire de l'URL (MTN MoMo). La "
        "notification n'est qu'un signal : le paiement n'est acquis qu'après interrogation de "
        "l'opérateur. Un doublon reçoit la même réponse."
    ),
    request={"application/json": OpenApiTypes.OBJECT},
    responses={
        200: inline_serializer("WebhookAck", {"status": drf_serializers.CharField()}),
        400: _error(
            "`unreadable_notification`, `amount_mismatch`, `currency_mismatch`, "
            "`unusable_confirmation`."
        ),
        401: _error("Jeton faux ou absent, commande inconnue (`invalid_notification_token`)."),
        403: _error("Adresse source refusée (`forbidden_source`)."),
        404: _error("Opérateur inconnu (`not_found`)."),
        409: _error("`payment_reference_conflict`."),
        413: _error("`payload_too_large`."),
        429: _error("Trop d'interrogations demandées (`rate_limited`)."),
        503: _error("À renvoyer (`payment_unconfirmed`, `operator_unavailable`)."),
    },
)
webhook = extend_schema(operation_id="payments_webhook", **_WEBHOOK)
webhook_put = extend_schema(operation_id="payments_webhook_put", **_WEBHOOK)
