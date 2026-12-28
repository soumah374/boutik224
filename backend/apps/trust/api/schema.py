"""Documentation OpenAPI des transactions (BE-032), tenue à part pour garder les vues minces."""

from typing import Any

from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
)

from apps.core.api.schema_hooks import ERROR_REF

from . import serializers

TAG = "Transactions"
_SHOP_EXAMPLE = {
    "id": 31,
    "method": "qr",
    "status": "confirmed",
    "day": "2026-12-28",
    "created_at": "2026-12-28T10:00:00Z",
    "confirmed_at": "2026-12-28T10:00:00Z",
}
_CLIENT_EXAMPLE = {**_SHOP_EXAMPLE, "shop": {"id": 7, "name": "Atelier Mariama"}}
_SCANNED_URL = "https://boutik224.example/q/7.1.Zm9vYmFyYmF6cXV4MTIzNA/"
_PAGE_PARAMETERS = [
    OpenApiParameter("cursor", str, description="Curseur de page."),
    OpenApiParameter("limit", int, description="Taille de page (20 par défaut, 100 au plus)."),
]


def _error(description: str) -> OpenApiResponse:
    return OpenApiResponse(description=description, response={"$ref": ERROR_REF})


def _error_example(code: str, message: str, status_code: str) -> Any:
    return OpenApiExample(
        code,
        value={"code": code, "message": message, "details": {}},
        response_only=True,
        status_codes=[status_code],
    )


create = extend_schema(
    tags=[TAG],
    summary="Confirmer une prestation en scannant le QR",
    description=(
        "Le client connecté envoie le jeton du QR (ou l'URL scannée, jamais suivie). La "
        "transaction est créée confirmée. Une seule par jour (heure de Conakry), par client et "
        "par boutique, même annulée. Quota par compte."
    ),
    operation_id="transactions_create",
    request=serializers.QrScanSerializer,
    responses={
        201: serializers.ClientTransactionSerializer,
        400: _error("`invalid_qr_token` (falsifié, révoqué, vitrine inactive) ou validation."),
        403: _error("`own_shop` (sa propre boutique) ou `account_unavailable`."),
        409: _error("`daily_transaction_exists` : déjà enregistrée aujourd'hui."),
    },
    examples=[
        OpenApiExample(
            "Scan",
            value={"qr_token": _SCANNED_URL},
            request_only=True,
        ),
        OpenApiExample(
            "Confirmée", value=_CLIENT_EXAMPLE, response_only=True, status_codes=["201"]
        ),
        _error_example("invalid_qr_token", "Ce QR code n'est pas valide.", "400"),
        _error_example("own_shop", "Vous ne pouvez pas confirmer chez vous.", "403"),
        _error_example("daily_transaction_exists", "Déjà enregistrée aujourd'hui.", "409"),
    ],
)

mine = extend_schema(
    tags=[TAG],
    summary="Mes transactions",
    description="Transactions du client connecté, de la plus récente à la plus ancienne.",
    operation_id="transactions_list",
    parameters=_PAGE_PARAMETERS,
    responses={200: serializers.ClientTransactionSerializer(many=True)},
    examples=[OpenApiExample("Transaction", value=_CLIENT_EXAMPLE, response_only=True)],
)

shop_transactions = extend_schema(
    tags=[TAG],
    summary="Transactions de ma vitrine",
    description="Propriétaire seul. Aucune information sur les clients.",
    operation_id="shops_transactions_list",
    parameters=_PAGE_PARAMETERS,
    responses={
        200: serializers.ShopTransactionSerializer(many=True),
        403: _error("`not_owner`."),
        404: _error("Vitrine inconnue ou non visible."),
    },
    examples=[OpenApiExample("Transaction", value=_SHOP_EXAMPLE, response_only=True)],
)
