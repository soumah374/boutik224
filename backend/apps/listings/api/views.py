import uuid
from typing import cast

from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core.api.schema_hooks import ERROR_REF

from .. import selectors, services
from . import serializers

TAG = "Médias"
_MEDIA_ID = "5b0c1f5e-8f3b-4c1e-9d6a-2f4f7e0a1b11"


def _error(description: str) -> OpenApiResponse:
    return OpenApiResponse(description=description, response={"$ref": ERROR_REF})


def _user(request: Request) -> User:
    return cast(User, request.user)


class UploadUrlView(APIView):
    @extend_schema(
        operation_id="media_upload_url",
        tags=[TAG],
        summary="Obtenir une URL d'envoi direct (présignée, 10 min)",
        description=(
            "Étape 1 : le client demande un envoi. Étape 2 : il fait un `POST multipart/form-data` "
            "vers `upload.url` avec TOUS les champs de `upload.fields` puis, en dernier, le champ "
            "`file`. Étape 3 : `POST /media/{id}/complete/`. Types : JPEG, PNG, WebP ; 5 Mo "
            "maximum (imposés aussi par le stockage). Réservé aux comptes professionnels (MVP). "
            "L'URL expire après `expires_in` secondes."
        ),
        request=serializers.UploadUrlRequestSerializer,
        responses={
            201: serializers.UploadUrlResponseSerializer,
            400: _error("Type non image ou taille > 5 Mo (`validation_error`)."),
            401: _error("Non authentifié."),
            403: _error("Compte non professionnel (`not_professional`)."),
            429: _error("Trop de demandes (`rate_limited`)."),
        },
        examples=[
            OpenApiExample(
                "Requête",
                value={"content_type": "image/jpeg", "size": 204800},
                request_only=True,
            ),
            OpenApiExample(
                "Réponse",
                value={
                    "media_id": _MEDIA_ID,
                    "upload": {
                        "url": "https://s3.example/boutik224-media",
                        "fields": {"key": f"uploads/7/{_MEDIA_ID}", "Content-Type": "image/jpeg"},
                    },
                    "expires_in": 600,
                    "max_bytes": 5242880,
                },
                response_only=True,
                status_codes=["201"],
            ),
        ],
    )
    def post(self, request: Request) -> Response:
        serializer = serializers.UploadUrlRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ticket = services.create_upload(_user(request), **serializer.validated_data)
        body = serializers.UploadUrlResponseSerializer(
            {
                "media_id": ticket.media.pk,
                "upload": {"url": ticket.post.url, "fields": ticket.post.fields},
                "expires_in": ticket.expires_in,
                "max_bytes": ticket.max_bytes,
            }
        )
        return Response(body.data, status=status.HTTP_201_CREATED)


class MediaCompleteView(APIView):
    @extend_schema(
        operation_id="media_complete",
        tags=[TAG],
        summary="Confirmer l'envoi et lancer les miniatures",
        description=(
            "À appeler une fois le fichier déposé. Contrôle le fichier (taille, type réel) puis "
            "lance le traitement asynchrone (miniatures WebP 200/600/1200 px, sans EXIF). "
            "Idempotent. "
            "Suivre l'avancement avec `GET /media/{id}/` jusqu'à `status = ready`."
        ),
        request=None,
        responses={
            200: serializers.MediaSerializer,
            400: _error("Fichier trop gros (`file_too_large`)."),
            401: _error("Non authentifié."),
            403: _error("Compte non professionnel (`not_professional`)."),
            404: _error("Média inconnu ou d'un autre compte."),
            409: _error("Fichier pas encore déposé (`upload_missing`)."),
            422: _error("Le fichier n'est pas une image valide (`invalid_image`)."),
        },
    )
    def post(self, request: Request, media_id: uuid.UUID) -> Response:
        try:
            media = services.complete_upload(_user(request), media_id)
        except services.MediaNotFoundError:
            raise NotFound from None
        return Response(serializers.MediaSerializer(media).data)


class MediaDetailView(APIView):
    @extend_schema(
        operation_id="media_detail",
        tags=[TAG],
        summary="État d'un média et URL des miniatures",
        responses={
            200: serializers.MediaSerializer,
            401: _error("Non authentifié."),
            404: _error("Média inconnu ou d'un autre compte."),
        },
        examples=[
            OpenApiExample(
                "Prêt",
                value={
                    "id": _MEDIA_ID,
                    "status": "ready",
                    "width": 1600,
                    "height": 1200,
                    "variants": {
                        "200": f"https://media.example/media/{_MEDIA_ID}/200.webp",
                        "600": f"https://media.example/media/{_MEDIA_ID}/600.webp",
                        "1200": f"https://media.example/media/{_MEDIA_ID}/1200.webp",
                    },
                },
                response_only=True,
            )
        ],
    )
    def get(self, request: Request, media_id: uuid.UUID) -> Response:
        media = selectors.get_media_of(_user(request).pk, media_id)
        if media is None:
            raise NotFound
        return Response(serializers.MediaSerializer(media).data)
