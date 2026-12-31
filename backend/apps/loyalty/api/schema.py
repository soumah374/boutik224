"""Documentation OpenAPI du programme de fidélité, à part pour garder les vues minces."""

from typing import Any

from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema

from apps.core.api.schema_hooks import ERROR_REF

from . import serializers

TAG = "Fidélité"
_STAMPS = {"kind": "stamps", "goal": 10, "reward": "Une coupe offerte", "points_per_visit": 1}
_POINTS = {"kind": "points", "goal": 500, "reward": "Une retouche", "points_per_visit": 50}


def _error(description: str) -> OpenApiResponse:
    return OpenApiResponse(description=description, response={"$ref": ERROR_REF})


def _error_example(code: str, message: str, status_code: str) -> Any:
    return OpenApiExample(
        code,
        value={"code": code, "message": message, "details": {}},
        response_only=True,
        status_codes=[status_code],
    )


_NOT_OWNER = _error("`not_owner` ou `account_unavailable`.")
_WRITE_FORBIDDEN = _error(
    "`not_owner`, `account_unavailable`, ou `not_professional` : le compte n'est plus "
    "professionnel."
)
_HIDDEN = "`not_found` : vitrine inconnue ou non visible"

retrieve = extend_schema(
    tags=[TAG],
    summary="Programme de fidélité d'une vitrine",
    description=(
        "Public quand la vitrine est active ; le propriétaire voit le sien quel que soit l'état "
        "de sa vitrine."
    ),
    operation_id="shops_loyalty_program_retrieve",
    responses={
        200: serializers.ProgramSerializer,
        404: _error(f"{_HIDDEN} ; `no_loyalty_program` : pas de programme actif."),
    },
    examples=[
        OpenApiExample("Tampons", value=_STAMPS, response_only=True, status_codes=["200"]),
        OpenApiExample("Points", value=_POINTS, response_only=True, status_codes=["200"]),
        _error_example("no_loyalty_program", "Aucun programme de fidélité actif.", "404"),
    ],
)

create = extend_schema(
    tags=[TAG],
    summary="Créer le programme de fidélité",
    description="Propriétaire professionnel seul ; un seul programme actif par vitrine.",
    operation_id="shops_loyalty_program_create",
    request=serializers.ProgramCreateSerializer,
    responses={
        201: serializers.ProgramSerializer,
        400: _error("`validation_error`, champs en cause dans `details`."),
        403: _WRITE_FORBIDDEN,
        404: _error(f"{_HIDDEN}."),
        409: _error("`loyalty_program_exists` ou `shop_closed`."),
    },
    examples=[
        OpenApiExample("Tampons", value=_STAMPS, request_only=True),
        _error_example(
            "loyalty_program_exists", "Un programme est déjà actif pour cette vitrine.", "409"
        ),
    ],
)

update = extend_schema(
    tags=[TAG],
    summary="Modifier le programme actif",
    description=(
        "Propriétaire professionnel seul. Champs partiels. Les cartes en cours gardent leurs "
        "conditions ; les nouvelles prennent les dernières. Le type ne change pas."
    ),
    operation_id="shops_loyalty_program_update",
    request=serializers.ProgramUpdateSerializer,
    responses={
        200: serializers.ProgramSerializer,
        400: _error("`validation_error`, champs en cause dans `details`."),
        403: _WRITE_FORBIDDEN,
        404: _error(f"{_HIDDEN} ; `no_loyalty_program`."),
    },
    examples=[OpenApiExample("Nouvel objectif", value={"goal": 8}, request_only=True)],
)

stop = extend_schema(
    tags=[TAG],
    summary="Arrêter le programme actif",
    description=(
        "Propriétaire seul. Plus aucune nouvelle carte ; les cartes existantes restent honorées."
    ),
    operation_id="shops_loyalty_program_stop",
    responses={
        204: None,
        403: _NOT_OWNER,
        404: _error(f"{_HIDDEN} ; `no_loyalty_program`."),
    },
)
