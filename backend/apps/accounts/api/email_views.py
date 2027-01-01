"""Endpoints de l'adresse e-mail (BE-014-a). La logique est dans `email_services`."""

from django.conf import settings
from drf_spectacular.utils import OpenApiExample, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import Serializer
from rest_framework.views import APIView

from apps.core.client_ip import get_client_ip
from apps.core.mailer import email_is_enabled
from apps.core.sms import sms_is_configured

from .. import email_services, worker_health
from . import serializers
from .views import _current_device_pk, _error, _user

_TAGS = ["Adresse e-mail"]
_NO_STORE = {"Cache-Control": "no-store"}
_CHALLENGE = OpenApiExample(
    "Code envoyé",
    value={"expires_in": 300, "challenge_id": "3q2-7wEjRWeJq83vASNFZ4mrze8BI0VniavN7wEjRWc"},
    response_only=True,
    status_codes=["202"],
)
_PROOF = {"challenge_id": "3q2-7wEjRWeJq83vASNFZ4mrze8BI0VniavN7wEjRWc", "code": "048213"}
_UNAVAILABLE = _error("Envoi ou vérification impossible pour le moment (`otp_unavailable`).")


def _validated(serializer_class: type[Serializer], request: Request) -> dict:
    serializer = serializer_class(data=request.data)
    serializer.is_valid(raise_exception=True)
    return dict(serializer.validated_data)


def _challenge(challenge_id: str) -> Response:
    return Response(
        {"expires_in": int(settings.OTP_TTL_SECONDS), "challenge_id": challenge_id},
        status=status.HTTP_202_ACCEPTED,
        headers=_NO_STORE,
    )


class ChannelsView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="auth_channels",
        tags=["Authentification"],
        summary="Canaux disponibles pour recevoir un code",
        description=(
            "État de la plateforme, identique pour tout le monde : ne dit rien d'un compte. "
            "`email: false` : ne proposer ni le choix du canal ni l'ajout d'une adresse (canal "
            "éteint, ou envoi d'e-mails momentanément muet)."
        ),
        responses={200: serializers.ChannelsSerializer},
        examples=[OpenApiExample("Les deux", value={"sms": True, "email": True})],
    )
    def get(self, request: Request) -> Response:
        return Response(
            {
                "sms": sms_is_configured(),
                "email": email_is_enabled() and worker_health.email_ready(),
            }
        )


class EmailConfirmationView(APIView):
    @extend_schema(
        operation_id="me_email_confirmation",
        tags=_TAGS,
        summary="Recevoir le code qui autorise un changement d'adresse",
        description=(
            "Première étape de tout ajout, changement ou retrait : un code à 6 chiffres part au "
            "numéro du compte (`sms`, défaut) ou à l'adresse déjà vérifiée (`email`). Un code "
            "reçu par e-mail ne permet QUE de retirer l'adresse. 5 minutes, 3 essais, un seul "
            "usage. Compte sur les mêmes quotas que les codes de connexion du "
            "numéro (429 `rate_limited`). L'arrivée du message n'est pas garantie : en cas de "
            "doute, redemander."
        ),
        request=serializers.EmailConfirmationSerializer,
        responses={
            202: serializers.OtpExpirySerializer,
            400: _error("Corps invalide (`validation_error`)."),
            403: _error("Compte de l'équipe avec `email` (`email_not_allowed`)."),
            409: _error(
                "`email_not_set`, `email_channel_disabled`, ou numéro à revérifier "
                "(`phone_not_verified`)."
            ),
            429: _error("Quota dépassé (`rate_limited`)."),
            503: _UNAVAILABLE,
        },
        examples=[
            OpenApiExample("Par SMS", value={"channel": "sms"}, request_only=True),
            _CHALLENGE,
        ],
    )
    def post(self, request: Request) -> Response:
        data = _validated(serializers.EmailConfirmationSerializer, request)
        return _challenge(
            email_services.request_confirmation(
                _user(request), get_client_ip(request), data.get("channel", "sms")
            )
        )


class EmailStartView(APIView):
    @extend_schema(
        operation_id="me_email_add",
        tags=_TAGS,
        summary="Ajouter ou changer son adresse (envoie un code à la nouvelle)",
        description=(
            "Avec un code de confirmation reçu par SMS (`channel: sms`), envoie un code à la "
            "nouvelle adresse. Un code reçu par e-mail est refusé (`sms_confirmation_required`) "
            "sans être consommé. Rien n'est "
            "modifié tant qu'il n'est pas vérifié : l'ancienne adresse reste active. La réponse "
            "est la même si l'adresse est déjà liée à un autre compte (la boîte reçoit alors un "
            "message, sans code). Le code de confirmation est consommé ; une adresse mal formée "
            "ne le consomme pas."
        ),
        request=serializers.EmailStartSerializer,
        responses={
            202: serializers.OtpExpirySerializer,
            400: _error("Adresse invalide (`validation_error`) ou code refusé (`invalid_code`)."),
            403: _error("Compte de l'équipe (`email_not_allowed`)."),
            409: _error(
                "Canal éteint (`email_channel_disabled`) ou code de confirmation reçu par "
                "e-mail (`sms_confirmation_required`)."
            ),
            503: _UNAVAILABLE,
        },
        examples=[
            OpenApiExample(
                "Requête", value={"email": "mariama@example.com", **_PROOF}, request_only=True
            ),
            _CHALLENGE,
        ],
    )
    def post(self, request: Request) -> Response:
        data = _validated(serializers.EmailStartSerializer, request)
        challenge_id = email_services.start_link(
            _user(request),
            data["email"],
            challenge_id=data["challenge_id"],
            code=data["code"],
            client_ip=get_client_ip(request),
        )
        return _challenge(challenge_id)


class EmailVerifyView(APIView):
    @extend_schema(
        operation_id="me_email_verify",
        tags=_TAGS,
        summary="Vérifier la nouvelle adresse",
        description=(
            "Code reçu à la nouvelle adresse, avec le `challenge_id` de `POST /me/email/`. "
            "L'adresse devient active et le titulaire est prévenu (SMS, et ancienne adresse)."
        ),
        request=serializers.EmailProofSerializer,
        responses={
            200: serializers.EmailMaskedSerializer,
            400: _error("Code faux, expiré, déjà utilisé ou adresse refusée (`invalid_code`)."),
            403: _error("Compte de l'équipe (`email_not_allowed`)."),
            503: _UNAVAILABLE,
        },
        examples=[
            OpenApiExample("Requête", value=_PROOF, request_only=True),
            OpenApiExample(
                "Adresse vérifiée",
                value={"email_masked": "m***@e***.com"},
                response_only=True,
                status_codes=["200"],
            ),
        ],
    )
    def post(self, request: Request) -> Response:
        data = _validated(serializers.EmailProofSerializer, request)
        masked = email_services.confirm_link(_user(request), _current_device_pk(request), **data)
        return Response({"email_masked": masked}, headers=_NO_STORE)


class EmailRemovalView(APIView):
    @extend_schema(
        operation_id="me_email_remove",
        tags=_TAGS,
        summary="Retirer son adresse",
        description=(
            "Avec un code de confirmation (`POST /me/email/confirmation/`). Fonctionne même si "
            "le canal est éteint. 204 aussi s'il n'y avait pas d'adresse."
        ),
        request=serializers.EmailProofSerializer,
        responses={
            204: None,
            400: _error("Code refusé (`invalid_code`) ou corps invalide."),
            503: _UNAVAILABLE,
        },
        examples=[OpenApiExample("Requête", value=_PROOF, request_only=True)],
    )
    def post(self, request: Request) -> Response:
        data = _validated(serializers.EmailProofSerializer, request)
        email_services.remove_email(_user(request), _current_device_pk(request), **data)
        return Response(status=status.HTTP_204_NO_CONTENT)
