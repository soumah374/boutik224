from typing import Any, cast

from django.utils.decorators import method_decorator
from django.views.decorators.debug import sensitive_post_parameters
from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.authentication import SESSION_INVALID_CODE, SESSION_INVALID_MESSAGE
from apps.accounts.tokens import DEVICE_CLAIM
from apps.core.api.schema_hooks import ERROR_REF

from .. import services
from .serializers import PushTokenSerializer


def _user_pk(request: Request) -> int:
    return cast(int, request.user.pk)  # authentifié : IsAuthenticated est la permission par défaut


def _current_device_pk(request: Request) -> int:
    return int(cast(Any, request.auth)[DEVICE_CLAIM])


@method_decorator(sensitive_post_parameters("token"), name="dispatch")
class PushTokenView(APIView):
    @extend_schema(
        operation_id="me_push_token_register",
        tags=["Notifications"],
        summary="Enregistrer le jeton push de l'appareil connecté",
        description=(
            "Rattache le jeton FCM à l'appareil de la session courante et remplace le précédent. "
            "À appeler après chaque connexion et à chaque changement de jeton (idempotent). Un "
            "jeton déjà enregistré par un autre compte lui est retiré. Le nombre d'appareils "
            "notifiés par compte est borné : les plus anciens sont oubliés. La déconnexion et la "
            "suppression du compte retirent le jeton."
        ),
        request=PushTokenSerializer,
        responses={
            204: OpenApiResponse(description="Jeton enregistré."),
            400: OpenApiResponse(
                description="Jeton vide ou mal formé (`validation_error`).",
                response={"$ref": ERROR_REF},
            ),
        },
        examples=[OpenApiExample("Requête", value={"token": "jeton-fourni-par-firebase"})],  # nosec B105
    )
    def put(self, request: Request) -> Response:
        serializer = PushTokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not services.register_token(
            _user_pk(request), _current_device_pk(request), serializer.validated_data["token"]
        ):
            raise AuthenticationFailed(SESSION_INVALID_MESSAGE, code=SESSION_INVALID_CODE)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(
        operation_id="me_push_token_delete",
        tags=["Notifications"],
        summary="Ne plus notifier l'appareil connecté",
        description="Retire le jeton de l'appareil de la session courante. Idempotent.",
        responses={204: OpenApiResponse(description="Jeton retiré.")},
    )
    def delete(self, request: Request) -> Response:
        services.forget_device(_current_device_pk(request))
        return Response(status=status.HTTP_204_NO_CONTENT)
