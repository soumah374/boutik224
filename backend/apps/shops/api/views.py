from typing import Any, cast

from django.http import Http404
from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core.api.schema_hooks import ERROR_REF, EXTRA_401_PREFIX

from .. import photo_services, selectors, services
from ..errors import MediaUnknownError
from ..models import Shop
from . import serializers

TAG = "Vitrines"
_MEDIA_ID = "5b0c1f5e-8f3b-4c1e-9d6a-2f4f7e0a1b11"
_MEDIA_URL = f"https://media.boutik224.example/media/{_MEDIA_ID}"
_PHOTO_EXAMPLE = {
    "id": 3,
    "key": _MEDIA_ID,
    "images": {
        "200": {"url": f"{_MEDIA_URL}/200.webp", "width": 200, "height": 150},
        "600": {"url": f"{_MEDIA_URL}/600.webp", "width": 600, "height": 450},
        "1200": {"url": f"{_MEDIA_URL}/1200.webp", "width": 1200, "height": 900},
    },
}
_SHOP_EXAMPLE = {
    "id": 7,
    "name": "Atelier Mariama",
    "description": "Couture sur mesure et retouches, avec un essai avant chaque finition.",
    "status": "phone_verified",
    "trades": ["couture"],
    "trade_details": [{"code": "couture", "name": "Couture", "is_active": True}],
    "quartier": {"code": "almamya", "name": "Almamya"},
    "commune": {"code": "kaloum", "name": "Kaloum"},
    "location": {"lat": 9.5092, "lng": -13.7122},
    "opening_hours": {"mon": [["08:00", "18:00"]]},
    "phone": "+224622123456",
    "whatsapp_url": "https://wa.me/224622123456",
    "photos": [_PHOTO_EXAMPLE],
    "rating_average": 4.6,
    "rating_count": 12,
    "field_verified": False,
}


def _error(description: str) -> OpenApiResponse:
    return OpenApiResponse(description=description, response={"$ref": ERROR_REF})


def _user(request: Request) -> User:
    return cast(User, request.user)


def _shop_or_404(shop_id: int) -> Shop:
    shop = selectors.get_shop(shop_id)
    if shop is None:
        raise Http404
    return shop


def _body(request: Request, partial: bool, shop: Shop | None = None) -> dict[str, Any]:
    form = serializers.ShopWriteSerializer if partial else serializers.ShopCreateSerializer
    serializer = form(data=request.data, partial=partial, context={"shop": shop})
    serializer.is_valid(raise_exception=True)
    return dict(serializer.validated_data)


def _fresh(shop_id: int) -> dict[str, Any]:
    return dict(serializers.ShopSerializer(_shop_or_404(shop_id)).data)


class ShopCreateView(APIView):
    @extend_schema(
        operation_id="shops_create",
        tags=[TAG],
        summary="Créer ma vitrine",
        description=(
            "Ouvert aux comptes `client` et `pro`, une vitrine par compte. Un client devient "
            "professionnel (rôle `pro`) dans la même transaction, sans validation : ses jetons "
            "restent valables et les droits de professionnel valent aussitôt (relire `GET /me/`). "
            "Si la création échoue, il reste client. Créer la vitrine avant d'envoyer des "
            "photos. Sont exclus : l'équipe, les ambassadeurs et un compte qu'un administrateur "
            "a remis de professionnel en client. La vitrine naît "
            "`registered`, puis passe à `phone_verified` si le numéro du compte est vérifié "
            "(toujours le cas après une connexion OTP). `status` et `owner` ne sont pas "
            "modifiables. Pour devenir `active` : `POST /shops/{id}/activate/`."
        ),
        request=serializers.ShopCreateSerializer,
        responses={
            201: serializers.ShopSerializer,
            400: _error("Champ invalide ou inconnu (`validation_error`)."),
            401: _error(
                f"{EXTRA_401_PREFIX}`account_deleted`, compte supprimé pendant la requête."
            ),
            403: _error(
                "Compte exclu (`not_professional`, `details.reason` : `team`, `ambassador` ou "
                "`removed_by_admin`), ou suspendu pendant la requête (`account_disabled`)."
            ),
            409: _error(
                "Vitrine déjà existante (`shop_exists`). Avec `public_profile_consent_version` : "
                "`legal_version_outdated` (`details` donne la version en ligne) ou "
                "`legal_not_published` ; aucune vitrine n'est alors créée."
            ),
            429: _error("Trop de demandes de création (`rate_limited`, en-tête `Retry-After`)."),
            503: _error(
                "Aucun code court libre après plusieurs tirages (`short_code_unavailable`)."
            ),
        },
        examples=[
            OpenApiExample(
                "Requête",
                value={
                    "name": "Atelier Mariama",
                    "description": "Couture sur mesure et retouches.",
                    "trades": ["couture"],
                    "quartier": "almamya",
                    "location": {"lat": 9.5092, "lng": -13.7122},
                    "opening_hours": {"mon": [["08:00", "18:00"]]},
                    "phone": "622 12 34 56",
                    "whatsapp": "+224 622 12 34 56",
                },
                request_only=True,
            ),
            OpenApiExample(
                "Vitrine", value=_SHOP_EXAMPLE, response_only=True, status_codes=["201"]
            ),
        ],
    )
    def post(self, request: Request) -> Response:
        data = _body(request, partial=False)
        shop = services.create_shop(_user(request), **data)
        return Response(_fresh(shop.pk), status=status.HTTP_201_CREATED)


class MyShopView(APIView):
    @extend_schema(
        operation_id="shops_mine",
        tags=[TAG],
        summary="Ma vitrine",
        responses={
            200: serializers.ShopSerializer,
            401: _error("Non authentifié."),
            404: _error("Aucune vitrine."),
        },
    )
    def get(self, request: Request) -> Response:
        shop = selectors.get_shop_of(_user(request).pk)
        if shop is None:
            raise Http404
        return Response(serializers.ShopSerializer(shop).data)


class ShopDetailView(APIView):
    http_method_names = ["get", "patch", "head", "options"]

    def get_permissions(self) -> list[Any]:
        return [AllowAny()] if self.request.method == "GET" else [IsAuthenticated()]

    @extend_schema(
        operation_id="shops_retrieve",
        tags=[TAG],
        summary="Consulter une vitrine",
        description=(
            "Publique pour une vitrine `active` ; sinon visible de son seul propriétaire "
            "(404 pour les autres, sans révéler son existence). `photos` est dans l'ordre choisi, "
            "la première étant la couverture ; la liste peut être vide, même sur une vitrine "
            "`active` si un fichier a disparu."
        ),
        responses={200: serializers.ShopSerializer, 404: _error("Introuvable ou non publique.")},
    )
    def get(self, request: Request, shop_id: int) -> Response:
        shop = _shop_or_404(shop_id)
        is_owner = request.user.is_authenticated and shop.owner_id == request.user.pk
        if not shop.is_public and not is_owner:
            raise Http404
        return Response(serializers.ShopSerializer(shop).data)

    @extend_schema(
        operation_id="shops_partial_update",
        tags=[TAG],
        summary="Modifier ma vitrine (partiel)",
        description=(
            "Propriétaire uniquement. Champs absents inchangés ; `status`, `owner`, `id` refusés "
            "(400). Une vitrine `active` ne peut pas perdre son nom, ses métiers ou son quartier "
            "(422). Une vitrine `closed` n'est plus modifiable (409)."
        ),
        request=serializers.ShopWriteSerializer,
        responses={
            200: serializers.ShopSerializer,
            400: _error("Champ invalide (`validation_error`)."),
            401: _error("Non authentifié."),
            403: _error("Pas le propriétaire (`not_owner`)."),
            404: _error("Vitrine inconnue, ou non publique et vous n'en êtes pas le propriétaire."),
            409: _error("Vitrine fermée (`invalid_transition`)."),
            422: _error("Vitrine active qui deviendrait incomplète (`shop_incomplete`)."),
        },
    )
    def patch(self, request: Request, shop_id: int) -> Response:
        shop = _shop_or_404(shop_id)
        services.ensure_can_manage(_user(request), shop)  # avant le corps : rien ne filtre
        data = _body(request, partial=True, shop=shop)
        services.update_shop(_user(request), shop, **data)
        return Response(_fresh(shop_id))


class ShopActivateView(APIView):
    @extend_schema(
        operation_id="shops_activate",
        tags=[TAG],
        summary="Activer ma vitrine",
        description=(
            "`phone_verified` -> `active`, uniquement si la vitrine a un nom, au moins un métier, "
            "un quartier et au moins une photo (`POST /shops/{id}/photos/`). Sinon 422 "
            "`shop_incomplete` avec "
            "`details.missing` (sous-ensemble de `name`, `trades`, `quartier`, `photo`). "
            "Toute autre origine : 409 `invalid_transition`."
        ),
        request=None,
        responses={
            200: serializers.ShopSerializer,
            401: _error("Non authentifié."),
            403: _error("Pas le propriétaire (`not_owner`)."),
            404: _error("Vitrine inconnue, ou non publique et vous n'en êtes pas le propriétaire."),
            409: _error("Transition interdite (`invalid_transition`)."),
            422: _error("Vitrine incomplète (`shop_incomplete`)."),
        },
        examples=[
            OpenApiExample(
                "Incomplète",
                value={
                    "code": "shop_incomplete",
                    "message": "La vitrine est incomplète.",
                    "details": {"missing": ["photo"]},
                },
                response_only=True,
                status_codes=["422"],
            )
        ],
    )
    def post(self, request: Request, shop_id: int) -> Response:
        shop = _shop_or_404(shop_id)
        services.activate_shop(_user(request), shop)
        return Response(_fresh(shop_id))


class ShopPhotoCreateView(APIView):
    @extend_schema(
        operation_id="shops_photos_create",
        tags=[TAG],
        summary="Ajouter une photo à ma vitrine",
        description=(
            "Propriétaire professionnel uniquement. `media_id` : un de ses médias à l'état "
            "`ready` (envoi : `POST /media/upload-url/`, puis `complete`, puis attendre `ready`). "
            "La photo est placée après les autres ; la première est la couverture. Rejouer la "
            "même demande renvoie 200 sans doublon. 10 photos au plus. L'ancien champ `key` est "
            "refusé (400)."
        ),
        request=serializers.PhotoCreateSerializer,
        responses={
            200: serializers.PhotoSerializer,
            201: serializers.PhotoSerializer,
            400: _error("Saisie invalide (`validation_error`) ou limite atteinte (`photo_limit`)."),
            401: _error("Non authentifié."),
            403: _error(
                "Pas le propriétaire (`not_owner`), ou compte qui n'est plus professionnel "
                "(`not_professional`, `details.reason` : `removed_by_admin`, `ambassador`, "
                "`team` ou `client`)."
            ),
            404: _error("Vitrine (`not_found`) ou média (`media_not_found`) introuvable."),
            409: _error(
                "Média en traitement (`media_not_ready`) ou vitrine fermée (`invalid_transition`)."
            ),
            422: _error("Image refusée au traitement (`media_failed`)."),
        },
        examples=[
            OpenApiExample("Requête", value={"media_id": _MEDIA_ID}, request_only=True),
            OpenApiExample("Photo", value=_PHOTO_EXAMPLE, response_only=True, status_codes=["201"]),
            OpenApiExample(
                "Limite atteinte",
                value={
                    "code": "photo_limit",
                    "message": "Nombre maximal de photos atteint.",
                    "details": {"max": 10},
                },
                response_only=True,
                status_codes=["400"],
            ),
        ],
    )
    def post(self, request: Request, shop_id: int) -> Response:
        shop = _shop_or_404(shop_id)
        services.ensure_can_manage(_user(request), shop)  # avant le corps : rien ne filtre
        body = serializers.PhotoCreateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        photo, created = photo_services.add_photo(
            _user(request), shop, body.validated_data["media_id"]
        )
        items = serializers.serialize_photos([photo])
        if not items:  # média purgé entre l'écriture et la réponse
            raise MediaUnknownError()
        return Response(
            items[0],
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class ShopPhotoOrderView(APIView):
    @extend_schema(
        operation_id="shops_photos_order",
        tags=[TAG],
        summary="Réordonner mes photos",
        description=(
            "`ids` contient TOUTES les photos lues, une fois chacune, dans le nouvel ordre : la "
            "première devient la couverture. Sinon 400 `invalid_order` (`details` : `missing`, "
            "`unknown`, `duplicates`) et rien ne change : relire la vitrine puis recommencer."
        ),
        request=serializers.PhotoOrderSerializer,
        responses={
            200: serializers.PhotoOrderResponseSerializer,
            400: _error("Ordre incomplet ou invalide (`invalid_order`, `validation_error`)."),
            401: _error("Non authentifié."),
            403: _error("Pas le propriétaire (`not_owner`)."),
            404: _error("Vitrine inconnue, ou non publique et vous n'en êtes pas le propriétaire."),
            409: _error("Vitrine fermée (`invalid_transition`)."),
        },
        examples=[OpenApiExample("Requête", value={"ids": [5, 3, 4]}, request_only=True)],
    )
    def put(self, request: Request, shop_id: int) -> Response:
        shop = _shop_or_404(shop_id)
        services.ensure_can_manage(_user(request), shop)  # avant le corps : rien ne filtre
        body = serializers.PhotoOrderSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        ordered = photo_services.reorder_photos(_user(request), shop, body.validated_data["ids"])
        return Response({"results": serializers.serialize_photos(ordered)})


class ShopPhotoDeleteView(APIView):
    @extend_schema(
        operation_id="shops_photos_delete",
        tags=[TAG],
        summary="Retirer une photo de ma vitrine",
        description=(
            "Une vitrine active garde au moins une photo disponible (422). Le média peut être "
            "rajouté pendant 7 jours ; s'il ne sert plus nulle part, il est ensuite supprimé."
        ),
        responses={
            204: None,
            401: _error("Non authentifié."),
            403: _error("Pas le propriétaire (`not_owner`)."),
            404: _error(
                "Vitrine ou photo inconnue, ou non publique et vous n'en êtes pas le propriétaire."
            ),
            422: _error("Dernière photo d'une vitrine active (`shop_incomplete`)."),
        },
    )
    def delete(self, request: Request, shop_id: int, photo_id: int) -> Response:
        shop = _shop_or_404(shop_id)
        if not photo_services.remove_photo(_user(request), shop, photo_id):
            raise Http404
        return Response(status=status.HTTP_204_NO_CONTENT)
