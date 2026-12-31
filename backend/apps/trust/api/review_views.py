"""Avis vérifiés (BE-034). Vues minces : la logique est dans `review_services.py`."""

from django.http import Http404
from drf_spectacular.utils import OpenApiExample, extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.api.fields import PlainTextField, StrictIntegerField
from apps.core.pagination import DefaultCursorPagination
from apps.shops import services as shop_services

from .. import review_services, selectors
from ..models import Review
from .schema import _PAGE_PARAMETERS, _error
from .views import _user

TAG = "Avis"
_EXAMPLE = {
    "id": 12,
    "rating": 5,
    "text": "Très bon travail, livré à l'heure.",
    "created_at": "2026-12-30T10:00:00Z",
    "reply": "Merci, à bientôt !",
    "replied_at": "2026-12-30T12:00:00Z",
}


class ReviewWriteSerializer(serializers.Serializer):
    transaction_id = StrictIntegerField(min_value=1)
    rating = StrictIntegerField(min_value=1, max_value=5)
    text = PlainTextField(
        max_length=review_services.TEXT_MAX_LENGTH,
        allow_blank=True,
        default="",
        help_text="Texte brut ; les numéros de téléphone sont masqués.",
    )


class ReviewReplySerializer(serializers.Serializer):
    text = PlainTextField(max_length=review_services.TEXT_MAX_LENGTH)

    def validate_text(self, value: str) -> str:
        if not review_services.clean_text(value):
            raise serializers.ValidationError("Ce champ ne peut être vide.")
        return value


class ReviewSerializer(serializers.ModelSerializer):
    """Avis public : rien ne désigne son auteur."""

    class Meta:
        model = Review
        fields = ["id", "rating", "text", "created_at", "reply", "replied_at"]
        read_only_fields = fields


class ReviewPagination(DefaultCursorPagination):
    schema_example_url = "http://api.example.org/api/v1/shops/7/reviews/"


class ReviewCreateView(APIView):
    @extend_schema(
        operation_id="reviews_create",
        tags=[TAG],
        summary="Donner mon avis sur une prestation",
        description=(
            "Client d'une prestation confirmée, dans le délai en vigueur à la confirmation (30 "
            "jours par défaut, réglable). Un seul avis par prestation, "
            "publié tout de suite et non modifiable. `reviewable` dans `GET /transactions/` "
            "indique les prestations concernées."
        ),
        request=ReviewWriteSerializer,
        responses={
            201: ReviewSerializer,
            400: _error("Note hors de 1 à 5 ou texte invalide (`validation_error`)."),
            401: _error("Non authentifié."),
            403: _error(
                "Pas de prestation confirmée à votre nom (`no_confirmed_transaction`), ou "
                "`account_unavailable`."
            ),
            409: _error(
                "`review_exists`, `review_window_closed`, `shop_unavailable`, ou `dispute_open` "
                "tant que la contestation de ce passage n'est pas décidée."
            ),
        },
        examples=[
            OpenApiExample(
                "Avis",
                value={"transaction_id": 31, "rating": 5, "text": "Très bon travail."},
                request_only=True,
            ),
            OpenApiExample("Publié", value=_EXAMPLE, response_only=True, status_codes=["201"]),
        ],
    )
    def post(self, request: Request) -> Response:
        body = ReviewWriteSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        review = review_services.create_review(_user(request), **body.validated_data)
        return Response(ReviewSerializer(review).data, status=status.HTTP_201_CREATED)


class ShopReviewListView(APIView):
    permission_classes = [AllowAny]
    pagination_class = ReviewPagination

    @extend_schema(
        operation_id="shops_reviews_list",
        tags=[TAG],
        summary="Avis d'une vitrine",
        description="Public, du plus récent au plus ancien. L'auteur n'est jamais indiqué.",
        parameters=_PAGE_PARAMETERS,
        responses={
            200: ReviewSerializer(many=True),
            404: _error("Vitrine inconnue, ou non publique et vous n'en êtes pas le propriétaire."),
        },
    )
    def get(self, request: Request, shop_id: int) -> Response:
        shop = shop_services.shop_ref(shop_id)
        if shop is None or not (shop.is_public or shop.owner_id == request.user.pk):
            raise Http404
        paginator = ReviewPagination()
        page = paginator.paginate_queryset(selectors.visible_reviews(shop_id), request, view=self)
        return paginator.get_paginated_response(ReviewSerializer(page, many=True).data)


class ShopReviewReplyView(APIView):
    @extend_schema(
        operation_id="shops_reviews_reply",
        tags=[TAG],
        summary="Répondre publiquement à un avis",
        description="Propriétaire de la vitrine. Une nouvelle réponse remplace la précédente.",
        request=ReviewReplySerializer,
        responses={
            200: ReviewSerializer,
            400: _error("Texte vide ou trop long (`validation_error`)."),
            401: _error("Non authentifié."),
            403: _error("Pas le propriétaire (`not_owner`), ou `account_unavailable`."),
            404: _error("Vitrine ou avis inconnu, ou avis retiré."),
        },
        examples=[
            OpenApiExample("Réponse", value={"text": "Merci, à bientôt !"}, request_only=True),
            OpenApiExample("Publiée", value=_EXAMPLE, response_only=True, status_codes=["200"]),
        ],
    )
    def put(self, request: Request, shop_id: int, review_id: int) -> Response:
        body = ReviewReplySerializer(data=request.data)
        body.is_valid(raise_exception=True)
        review = review_services.reply_to_review(
            _user(request), shop_id, review_id, body.validated_data["text"]
        )
        return Response(ReviewSerializer(review).data)
