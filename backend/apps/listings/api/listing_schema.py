"""Documentation OpenAPI des annonces (BE-024), tenue à part pour garder les vues minces."""

from typing import Any

from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
)

from apps.core.api.schema_hooks import ERROR_REF, EXTRA_401_PREFIX

from ..models import Listing
from . import listing_serializers as serializers

TAG = "Annonces"
_MEDIA_ID = "5b0c1f5e-8f3b-4c1e-9d6a-2f4f7e0a1b11"
_MEDIA_URL = f"https://media.boutik224.example/media/{_MEDIA_ID}"
_LISTING_EXAMPLE = {
    "id": 42,
    "shop": {
        "id": 7,
        "name": "Atelier Mariama",
        "quartier": {"code": "almamya", "name": "Almamya"},
        "commune": {"code": "kaloum", "name": "Kaloum"},
        "trades": ["couture"],
    },
    "kind": "product",
    "title": "Boubou brodé",
    "description": "Bazin riche, fait à la main.",
    "price": 150000,
    "category": {"code": "vetements", "name": "Vêtements"},
    "stock": 3,
    "status": "published",
    "boost": None,
    "publication_error": None,
    "photos": [
        {
            "media_id": _MEDIA_ID,
            "position": 0,
            "status": "ready",
            "images": {
                "200": {"url": f"{_MEDIA_URL}/200.webp", "width": 200, "height": 150},
                "600": {"url": f"{_MEDIA_URL}/600.webp", "width": 600, "height": 450},
                "1200": {"url": f"{_MEDIA_URL}/1200.webp", "width": 1200, "height": 900},
            },
        }
    ],
    "published_at": "2026-12-24T10:00:00Z",
    "expires_at": "2027-02-22T10:00:00Z",
    "archives_at": None,
    "created_at": "2026-12-24T09:58:00Z",
    "updated_at": "2026-12-24T10:00:00Z",
}
_PAGE_PARAMETERS = [
    OpenApiParameter("cursor", str, description="Curseur de page."),
    OpenApiParameter("limit", int, description="Taille de page (20 par défaut, 100 au plus)."),
]


def _error(description: str) -> OpenApiResponse:
    return OpenApiResponse(description=description, response={"$ref": ERROR_REF})


def _error_example(name: str, code: str, message: str, status_code: str, **details: Any) -> Any:
    return OpenApiExample(
        name,
        value={"code": code, "message": message, "details": details},
        response_only=True,
        status_codes=[status_code],
    )


def _example(status_code: str = "200") -> OpenApiExample:
    return OpenApiExample(
        "Annonce", value=_LISTING_EXAMPLE, response_only=True, status_codes=[status_code]
    )


_OWNER_ERRORS = {
    401: _error("Non authentifié."),
    403: _error("Pas le propriétaire d'une annonce publique (`not_owner`)."),
    404: _error("Annonce inconnue, supprimée, ou non publique et vous n'en êtes pas propriétaire."),
}
_MEDIA_ERRORS = "Photo inconnue ou d'un autre compte (`media_not_found`)."

create = extend_schema(
    operation_id="listings_create",
    tags=[TAG],
    summary="Créer une annonce (brouillon)",
    description=(
        "Réservé aux comptes professionnels qui ont une vitrine non fermée. L'annonce naît "
        "`draft` : la publier avec `POST /listings/{id}/publish/`. Un produit exige `price` et "
        "`category` ; un service peut être « sur devis » (`price` nul) et n'a pas de `stock`. "
        "`photos` : médias envoyés et confirmés (`uploaded` ou `ready`), 5 au plus."
    ),
    request=serializers.ListingCreateSerializer,
    responses={
        201: serializers.ListingSerializer,
        400: _error("Saisie invalide (`validation_error`) ou plus de 5 photos (`photo_limit`)."),
        401: _error(f"{EXTRA_401_PREFIX}`account_deleted`, compte supprimé pendant la requête."),
        403: _error("Compte non professionnel (`not_professional`)."),
        404: _error(_MEDIA_ERRORS),
        409: _error(
            "Pas de vitrine (`shop_required`), vitrine fermée (`shop_closed`), plafond d'annonces "
            "atteint (`listing_limit`, 100 non supprimées) ou photo pas encore confirmée "
            "(`media_not_ready`)."
        ),
        422: _error("Image refusée au traitement (`media_failed`)."),
    },
    examples=[
        OpenApiExample(
            "Requête",
            value={
                "kind": "product",
                "title": "Boubou brodé",
                "description": "Bazin riche, fait à la main.",
                "price": 150000,
                "category": "vetements",
                "stock": 3,
                "photos": [_MEDIA_ID],
            },
            request_only=True,
        ),
        _error_example(
            "Trop de photos", "photo_limit", "Une annonce a 5 photos au plus.", "400", max=5
        ),
    ],
)

mine = extend_schema(
    operation_id="listings_mine",
    tags=[TAG],
    summary="Mes annonces",
    description=(
        "Toutes mes annonces non supprimées, des plus récentes aux plus anciennes. Une annonce "
        "publiée sans mise à jour expire (`expires_at`), puis est archivée (`archives_at`) si "
        "elle n'est pas remise en vente."
    ),
    parameters=[
        OpenApiParameter("status", str, enum=Listing.Status.values, description="Filtre par état."),
        *_PAGE_PARAMETERS,
    ],
    responses={
        200: serializers.ListingSerializer(many=True),
        400: _error("État inconnu (`validation_error`)."),
        401: _error("Non authentifié."),
    },
)

shop_listings = extend_schema(
    operation_id="shops_listings_list",
    tags=[TAG],
    summary="Annonces d'une vitrine",
    description=(
        "Annonces `published` et `boosted` d'une vitrine `active`, des plus récentes aux plus "
        "anciennes. Le propriétaire peut aussi les prévisualiser quand sa vitrine n'est pas active."
    ),
    parameters=_PAGE_PARAMETERS,
    responses={
        200: serializers.ListingSerializer(many=True),
        404: _error("Vitrine inconnue ou non publique."),
    },
)

retrieve = extend_schema(
    operation_id="listings_retrieve",
    tags=[TAG],
    summary="Consulter une annonce",
    description=(
        "Publique si `published` ou `boosted` dans une vitrine `active` ; sinon visible de son "
        "seul propriétaire (404 pour les autres)."
    ),
    responses={200: serializers.ListingSerializer, 404: _error("Introuvable ou non publique.")},
    examples=[_example()],
)

update = extend_schema(
    operation_id="listings_partial_update",
    tags=[TAG],
    summary="Modifier mon annonce (partiel)",
    description=(
        "Champs absents inchangés ; `kind` et l'état ne se modifient pas. `photos` remplace la "
        "liste dans l'ordre donné (`[]` les retire). Sur une annonce `published` ou "
        "`boosted`, les changements sont immédiats et les photos doivent être `ready`. En "
        "`processing`, la publication est réévaluée. Une annonce `suspended` ne se modifie pas."
    ),
    request=serializers.ListingUpdateSerializer,
    responses={
        200: serializers.ListingSerializer,
        400: _error("Saisie invalide (`validation_error`) ou plus de 5 photos (`photo_limit`)."),
        **_OWNER_ERRORS,
        403: _error("Pas le propriétaire (`not_owner`) ou compte non pro (`not_professional`)."),
        404: _error(f"Annonce introuvable (`not_found`). {_MEDIA_ERRORS}"),
        409: _error(
            "Annonce archivée (`invalid_transition`), suspendue (`listing_suspended`) ou photo "
            "pas prête."
        ),
        422: _error("Image refusée au traitement (`media_failed`)."),
    },
    examples=[OpenApiExample("Requête", value={"price": 120000}, request_only=True), _example()],
)

delete = extend_schema(
    operation_id="listings_delete",
    tags=[TAG],
    summary="Supprimer mon annonce",
    description=(
        "Définitif, depuis tout état : l'annonce disparaît de toutes les lectures, son texte et "
        "ses photos sont retirés. Une photo qui ne sert plus nulle part est supprimée 7 "
        "jours après."
    ),
    responses={204: None, **_OWNER_ERRORS},
)


def _action(
    operation_id: str, summary: str, description: str, conflict: str, **responses: Any
) -> Any:
    return extend_schema(
        operation_id=operation_id,
        tags=[TAG],
        summary=summary,
        description=f"{description} Redemander dans l'état atteint est sans effet (200).",
        request=None,
        responses={
            200: serializers.ListingSerializer,
            **_OWNER_ERRORS,
            409: _error(conflict),
            **responses,
        },
        examples=[
            _error_example(
                "Transition interdite",
                "invalid_transition",
                "Ce changement d'état n'est pas autorisé.",
                "409",
                **{"from": "suspended", "to": "sold"},
            )
        ],
    )


publish = _action(
    "listings_publish",
    "Publier ou remettre en vente",
    "Depuis `draft`, `sold` ou `expired`. Réponse `published` si les photos sont prêtes (ou "
    "absentes), sinon `processing` : relire l'annonce jusqu'à `published`, ou `draft` avec "
    "`publication_error`. Exige une vitrine `active`. 20 publications par vitrine et par jour.",
    "Transition interdite (`invalid_transition`) ou vitrine non active (`shop_not_active`).",
    **{"429": _error("Trop de publications aujourd'hui (`rate_limited`, en-tête `Retry-After`).")},
)
cancel_publication = _action(
    "listings_cancel_publication",
    "Annuler une publication en cours",
    "`processing` vers `draft`.",
    "Transition interdite (`invalid_transition`).",
)
sold = _action(
    "listings_sold",
    "Marquer comme vendue",
    "`published` ou `boosted` vers `sold`.",
    "Transition interdite (`invalid_transition`).",
)
archive = _action(
    "listings_archive",
    "Archiver mon annonce",
    "Depuis tout état sauf `suspended`. Définitif : une annonce archivée ne se modifie ni ne se "
    "republie.",
    "Annonce suspendue (`listing_suspended`).",
)
