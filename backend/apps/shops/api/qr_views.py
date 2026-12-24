"""QR code et lien court de la vitrine (BE-023, F-12) : propriétaire et liens publics."""

from typing import Any, cast

from django.http import Http404, HttpResponse, HttpResponseRedirect
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema
from rest_framework.negotiation import DefaultContentNegotiation
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core.api.schema_hooks import ERROR_REF
from apps.core.client_ip import get_client_ip

from .. import qr, selectors, services
from ..errors import InvalidQrTokenError
from ..models import Shop
from . import serializers

TAG = "Vitrines"
NO_STORE = "no-store"
_LINKS_EXAMPLE = {
    "short_code": "k7m2xq9d",
    "short_url": "https://boutik224.example/s/k7m2xq9d/",
    "qr_url": "https://boutik224.example/q/7.1.Zm9vYmFyYmF6cXV4MTIzNA/",
    "version": 1,
    "rotated_at": None,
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


def _links_response(links: services.QrLinks) -> Response:
    response = Response(serializers.QrLinksSerializer(links).data)
    response["Cache-Control"] = NO_STORE  # l'URL du QR contient le jeton
    return response


_OWNER_ERRORS = {
    401: _error("Non authentifié."),
    403: _error("Pas le propriétaire (`not_owner`)."),
    404: _error("Vitrine inconnue, ou non publique et vous n'en êtes pas le propriétaire."),
    409: _error("Vitrine fermée (`invalid_transition`)."),
}


class ShopQrView(APIView):
    @extend_schema(
        operation_id="shops_qr_retrieve",
        tags=[TAG],
        summary="Lien court et QR code de ma vitrine",
        description=(
            "Propriétaire uniquement, quel que soit l'état de la vitrine sauf `closed` (409). "
            "`short_url` est le lien de partage, STABLE (il survit à la rotation). `qr_url` est "
            "l'URL encodée dans le QR, avec un jeton signé : confidentiel, valable jusqu'à la "
            "prochaine rotation. Les liens ne mènent à la vitrine que lorsqu'elle est `active`. "
            "Réponse `Cache-Control: no-store`."
        ),
        responses={200: serializers.QrLinksSerializer, **_OWNER_ERRORS},
        examples=[OpenApiExample("Liens", value=_LINKS_EXAMPLE, response_only=True)],
    )
    def get(self, request: Request, shop_id: int) -> Response:
        return _links_response(services.get_qr_links(_user(request), _shop_or_404(shop_id)))


class ShopQrRotateView(APIView):
    @extend_schema(
        operation_id="shops_qr_rotate",
        tags=[TAG],
        summary="Renouveler le QR code de ma vitrine",
        description=(
            "Révoque immédiatement le jeton courant (les anciens QR imprimés sont refusés) et "
            "en émet un nouveau. Le lien court `short_url` ne change pas. Propriétaire seul ; "
            "rotations concurrentes sérialisées."
        ),
        request=None,
        responses={200: serializers.QrLinksSerializer, **_OWNER_ERRORS},
    )
    def post(self, request: Request, shop_id: int) -> Response:
        return _links_response(services.rotate_qr(_user(request), _shop_or_404(shop_id)))


class _IgnoreAcceptNegotiation(DefaultContentNegotiation):
    """L'image n'est pas négociée : l'en-tête Accept (image/png...) ne doit pas donner 406."""

    def select_renderer(self, request: Request, renderers: Any, format_suffix: Any = None) -> Any:
        return renderers[0], renderers[0].media_type


def _image_schema(kind: str, media_type: str) -> Any:
    return extend_schema(
        operation_id=f"shops_qr_image_{kind}",
        tags=[TAG],
        summary=f"Image du QR code ({kind.upper()})",
        description=(
            "Image du QR courant (propriétaire seul), générée localement. "
            "`Cache-Control: no-store` : le QR change à la rotation. L'en-tête `Accept` est ignoré."
        ),
        responses={(200, media_type): OpenApiTypes.BINARY, **_OWNER_ERRORS},
    )


def _image_response(request: Request, shop_id: int, kind: str) -> HttpResponse:
    """Image du QR courant (propriétaire seul), générée localement, jamais mise en cache."""
    content = services.render_qr_image(_user(request), _shop_or_404(shop_id), kind)
    response = HttpResponse(content, content_type=qr.IMAGE_CONTENT_TYPES[kind])
    response["Cache-Control"] = NO_STORE  # le QR change à la rotation
    return response


class ShopQrPngView(APIView):
    content_negotiation_class = _IgnoreAcceptNegotiation

    @_image_schema("png", "image/png")
    def get(self, request: Request, shop_id: int) -> HttpResponse:
        return _image_response(request, shop_id, "png")


class ShopQrSvgView(APIView):
    content_negotiation_class = _IgnoreAcceptNegotiation

    @_image_schema("svg", "image/svg+xml")
    def get(self, request: Request, shop_id: int) -> HttpResponse:
        return _image_response(request, shop_id, "svg")


class _PublicLinkView(APIView):
    authentication_classes: list[Any] = []
    permission_classes = [AllowAny]

    def _redirect(self, shop: Shop) -> HttpResponseRedirect:
        # Cible issue de PUBLIC_BASE_URL : jamais de l'en-tête Host (pas de redirection ouverte).
        response = HttpResponseRedirect(qr.shop_page_url(shop.pk))
        response["Cache-Control"] = NO_STORE
        response["Referrer-Policy"] = "no-referrer"
        return response


_PUBLIC_RESPONSES = {
    302: OpenApiResponse(description="Redirection vers la page publique de la vitrine."),
    404: _error("Lien inconnu, falsifié, révoqué ou vitrine non active (indiscernables)."),
    429: _error("Trop de requêtes depuis cette adresse (`rate_limited`, en-tête `Retry-After`)."),
}


class ShortLinkView(_PublicLinkView):
    @extend_schema(
        operation_id="shops_short_link",
        tags=[TAG],
        summary="Lien court de partage d'une vitrine",
        description=(
            "Servi à la racine du site public (`/s/<code>/`, hors `/api/v1`). Redirige (302) vers "
            "la vitrine si elle est `active` ; sinon 404 identique à un code inconnu."
        ),
        auth=[],
        responses=_PUBLIC_RESPONSES,
    )
    def get(self, request: Request, code: str) -> HttpResponseRedirect:
        services.enforce_public_link_quota(get_client_ip(request))
        shop = services.resolve_short_code(code)
        if shop is None:
            raise Http404
        return self._redirect(shop)


class QrLinkView(_PublicLinkView):
    @extend_schema(
        operation_id="shops_qr_link",
        tags=[TAG],
        summary="Cible d'un QR code de vitrine",
        description=(
            "Servi à la racine du site public (`/q/<jeton>/`, hors `/api/v1`). Redirige (302) "
            "vers la vitrine si le jeton est authentique, courant (non révoqué) et la vitrine "
            "`active` ; sinon 404, sans distinguer les causes. Le jeton est masqué dans les "
            "journaux. "
            "L'application de confirmation d'une prestation utilise le même jeton (BE-032)."
        ),
        auth=[],
        responses=_PUBLIC_RESPONSES,
    )
    def get(self, request: Request, token: str) -> HttpResponseRedirect:
        services.enforce_public_link_quota(get_client_ip(request))
        try:
            shop = services.verify_qr_token(token)
        except InvalidQrTokenError:
            raise Http404 from None
        return self._redirect(shop)
