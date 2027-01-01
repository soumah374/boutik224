from typing import Any, cast

from django.conf import settings
from django.db.models import QuerySet
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiExample, OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.generics import ListAPIView
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.api.schema_hooks import ERROR_REF
from apps.core.client_ip import get_client_ip
from apps.core.pagination import DefaultCursorPagination

from .. import legal_services, selectors, services
from ..errors import LegalVersionOutdatedError
from ..models import Device, User
from ..tokens import DEVICE_CLAIM
from . import serializers


def _user(request: Request) -> User:
    return cast(User, request.user)  # authentifié : IsAuthenticated est la permission par défaut


def _current_device_pk(request: Request) -> int:
    """Appareil de la session courante : claim `device` de l'access, déjà validée."""
    return int(cast(Any, request.auth)[DEVICE_CLAIM])


def _error(description: str) -> OpenApiResponse:
    return OpenApiResponse(description=description, response={"$ref": ERROR_REF})


class OtpRequestView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes: list = []

    @extend_schema(
        operation_id="auth_otp_request",
        tags=["Authentification"],
        summary="Demander un code OTP (SMS, e-mail ou les deux)",
        description=(
            "Envoie un code à 6 chiffres au titulaire du numéro indiqué, par SMS ou, avec "
            "`channel`, à son adresse e-mail vérifiée (`email`) ou les deux (`both`). Sans "
            "compte ou sans adresse vérifiée, le code part par SMS avec la MÊME réponse. Un seul "
            "code par demande, un seul quota quel que soit le canal. Sert à la connexion comme à "
            "l'inscription : la réponse est STRICTEMENT identique que le numéro corresponde à un "
            "compte ou non (aucune énumération de comptes). Le code est valable `expires_in` "
            "secondes. La réponse porte un `challenge_id` propre à la demande, à renvoyer avec le "
            "code ; chaque demande a son code, une nouvelle n'annule pas les précédentes "
            "(la première connexion réussie les annule tous). Quotas sur un numéro : "
            "3 demandes / 15 min et 10 / jour par adresse IP, 9 / 15 min et 20 / jour toutes "
            "adresses confondues ; et 10 demandes / heure par adresse IP (429 `rate_limited`, "
            "en-tête `Retry-After`, jusqu'à 24 h). 202 : la demande est acceptée "
            "et le SMS part en arrière-plan "
            "(quelques secondes ; la réponse ne dépend pas du fournisseur SMS) ; son envoi et sa "
            "réception ne sont pas garantis : en cas d'échec, le code est supprimé et "
            "l'utilisateur peut redemander (dans la limite des quotas)."
        ),
        request=serializers.OtpRequestSerializer,
        parameters=[
            OpenApiParameter(
                name="Retry-After",
                type=OpenApiTypes.INT,
                location=OpenApiParameter.HEADER,
                response=[429],
                description="Secondes à attendre avant de réessayer.",
            )
        ],
        responses={
            202: serializers.OtpExpirySerializer,
            400: _error("Numéro invalide ou corps mal formé (`validation_error`, `parse_error`)."),
            429: _error("Quota dépassé (`rate_limited`) ; voir l'en-tête `Retry-After`."),
            409: _error(
                "`channel` demande l'e-mail alors que ce canal est éteint sur la plateforme "
                "(`email_channel_disabled`), pour tout numéro. Voir `GET /auth/channels/`."
            ),
            503: _error(
                "Demande impossible pour le moment (`otp_unavailable`) : Redis ou file de messages "
                "indisponible, aucun SMS n'est parti ; réessayer."
            ),
        },
        examples=[
            OpenApiExample("Requête", value={"phone": "622 12 34 56"}, request_only=True),
            OpenApiExample(
                "Par e-mail",
                value={"phone": "622 12 34 56", "channel": "email"},
                request_only=True,
            ),
            OpenApiExample(
                "Code envoyé",
                value={
                    "expires_in": 300,
                    "challenge_id": "3q2-7wEjRWeJq83vASNFZ4mrze8BI0VniavN7wEjRWc",
                },
                response_only=True,
                status_codes=["202"],
            ),
            OpenApiExample(
                "Numéro invalide",
                value={
                    "code": "validation_error",
                    "message": "Données invalides.",
                    "details": {"phone": ["Numéro de téléphone invalide : ..."]},
                },
                response_only=True,
                status_codes=["400"],
            ),
            OpenApiExample(
                "Quota dépassé",
                value={
                    "code": "rate_limited",
                    "message": "Trop de demandes. Réessayez plus tard.",
                    "details": {"retry_after": 600},
                },
                response_only=True,
                status_codes=["429"],
            ),
        ],
    )
    def post(self, request: Request) -> Response:
        serializer = serializers.OtpRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        challenge_id = services.request_otp(
            serializer.validated_data["phone"],
            get_client_ip(request),
            serializer.validated_data.get("channel", "sms"),
        )
        return Response(
            {"expires_in": int(settings.OTP_TTL_SECONDS), "challenge_id": challenge_id},
            status=status.HTTP_202_ACCEPTED,
            headers={"Cache-Control": "no-store"},
        )


class OtpVerifyView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes: list = []

    @extend_schema(
        operation_id="auth_otp_verify",
        tags=["Authentification"],
        summary="Vérifier le code OTP et obtenir les jetons",
        description=(
            "Vérifie un code à 6 chiffres. Connexion et inscription partagent ce point d'entrée : "
            "le compte est créé au premier passage réussi (`is_new_user`). Code reçu par SMS : "
            "envoyer le `challenge_id` de la demande ; seul le code de cette demande est essayé, "
            "3 essais au plus, puis il est invalidé. Code donné par l'équipe : ne pas envoyer "
            "`challenge_id` ; 3 essais par adresse IP, et le code est invalidé après 30 essais "
            "faux au total. Un code est à usage unique. Code faux, expiré, invalidé, jamais "
            "demandé, numéro inconnu, identifiant faux ou code de l'autre sorte : TOUJOURS la "
            "même réponse 401 `invalid_otp` (sans nombre d'essais restants). Le jeton de "
            "rafraîchissement est lié à `device_id` : une reconnexion sur le même appareil "
            "remplace l'ancien. Quotas, sur les tentatives refusées (429 `rate_limited`, en-tête "
            "`Retry-After`) : 20 / 15 min par IP, et 6 / 15 min par IP sur un même numéro, "
            "comptés à part pour chaque sorte de code (le code n'est alors pas lu). Ni les "
            "connexions réussies ni les 503 ne comptent."
        ),
        request=serializers.OtpVerifySerializer,
        parameters=[
            OpenApiParameter(
                name="Retry-After",
                type=OpenApiTypes.INT,
                location=OpenApiParameter.HEADER,
                response=[429],
                description="Secondes à attendre avant de réessayer.",
            )
        ],
        responses={
            200: serializers.TokenPairSerializer,
            400: _error("Corps invalide : numéro, code ou appareil (`validation_error`)."),
            401: _error("Code invalide, expiré ou invalidé (`invalid_otp`)."),
            403: _error("Compte désactivé (`account_disabled`), code prouvé."),
            429: _error("Quota dépassé (`rate_limited`) ; voir l'en-tête `Retry-After`."),
            503: _error("Vérification impossible pour le moment (`otp_unavailable`), réessayer."),
        },
        examples=[
            OpenApiExample(
                "Requête",
                value={
                    "phone": "622 12 34 56",
                    "code": "048213",
                    "challenge_id": "3q2-7wEjRWeJq83vASNFZ4mrze8BI0VniavN7wEjRWc",
                    "device_id": "0b6f3c1e-8a52-4d0a-9c1b-2f7e5a4d9c11",
                    "device_name": "Tecno Spark",
                },
                request_only=True,
            ),
            OpenApiExample(
                "Jetons émis",
                value={
                    "access": "eyJhbGciOiJIUzI1NiIs...",
                    "refresh": "eyJhbGciOiJIUzI1NiIs...",
                    "access_expires_in": 900,
                    "refresh_expires_in": 2592000,
                    "is_new_user": True,
                },
                response_only=True,
                status_codes=["200"],
            ),
            OpenApiExample(
                "Code invalide",
                value={"code": "invalid_otp", "message": "Code invalide ou expiré.", "details": {}},
                response_only=True,
                status_codes=["401"],
            ),
            OpenApiExample(
                "Compte désactivé",
                value={
                    "code": "account_disabled",
                    "message": "Ce compte est désactivé. Contactez le support.",
                    "details": {},
                },
                response_only=True,
                status_codes=["403"],
            ),
        ],
    )
    def post(self, request: Request) -> Response:
        services.enforce_verify_quota(get_client_ip(request))
        serializer = serializers.OtpVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        result = services.login_with_otp(
            get_client_ip(request),
            data["phone"],
            data["code"],
            data["device_id"],
            data.get("device_name", ""),
            challenge_id=data.get("challenge_id"),
        )
        issued = result.tokens
        return Response(
            {
                "access": issued.access,
                "refresh": issued.refresh,
                "access_expires_in": issued.access_expires_in,
                "refresh_expires_in": issued.refresh_expires_in,
                "is_new_user": result.is_new_user,
            },
            headers={"Cache-Control": "no-store"},
        )


class RefreshView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes: list = []

    @extend_schema(
        operation_id="auth_refresh",
        tags=["Authentification"],
        summary="Renouveler les jetons (rotation du jeton de rafraîchissement)",
        description=(
            "Échange un jeton de rafraîchissement contre un NOUVEAU couple access + refresh. "
            "L'ancien refresh cesse d'être valable : le client doit enregistrer le nouveau "
            "avant de l'utiliser. Réponse perdue (réseau) : un délai de grâce (60 s par défaut, "
            "réglable de 0 à 60 s par l'exploitation) court à partir de la rotation. Pendant ce "
            "délai, renvoyer le DERNIER refresh remplacé répond 200 avec le refresh COURANT (sans "
            "nouvelle rotation ; `refresh_expires_in` est la durée restante) et un access neuf ; "
            "le délai n'est pas prolongé. Toute autre présentation d'un refresh remplacé (délai "
            "dépassé, jeton plus ancien) est une RÉUTILISATION (vol possible) : 401 "
            "`invalid_token` ET révocation de toute la session de l'appareil (le refresh obtenu "
            "par rotation ne marche plus non plus) ; l'utilisateur doit se reconnecter par OTP. "
            "Jeton forgé, expiré, appareil révoqué, compte désactivé : MÊME 401 `invalid_token` "
            "(sans révocation pour un jeton forgé ou expiré). Quota : 60 requêtes / 15 min par IP."
        ),
        request=serializers.RefreshRequestSerializer,
        parameters=[
            OpenApiParameter(
                name="Retry-After",
                type=OpenApiTypes.INT,
                location=OpenApiParameter.HEADER,
                response=[429],
                description="Secondes à attendre avant de réessayer.",
            )
        ],
        responses={
            200: serializers.RefreshedTokensSerializer,
            400: _error("Corps invalide (`validation_error`, `parse_error`)."),
            401: _error("Jeton refusé, quelle qu'en soit la cause (`invalid_token`)."),
            429: _error("Quota dépassé (`rate_limited`) ; voir l'en-tête `Retry-After`."),
        },
        examples=[
            OpenApiExample(
                "Requête", value={"refresh": "eyJhbGciOiJIUzI1NiIs..."}, request_only=True
            ),
            OpenApiExample(
                "Nouveaux jetons",
                value={
                    "access": "eyJhbGciOiJIUzI1NiIs...",
                    "refresh": "eyJhbGciOiJIUzI1NiIs...",
                    "access_expires_in": 900,
                    "refresh_expires_in": 2592000,
                },
                response_only=True,
                status_codes=["200"],
            ),
            OpenApiExample(
                "Jeton refusé",
                value={
                    "code": "invalid_token",
                    "message": "Session invalide ou expirée. Reconnectez-vous.",
                    "details": {},
                },
                response_only=True,
                status_codes=["401"],
            ),
        ],
    )
    def post(self, request: Request) -> Response:
        services.enforce_refresh_quota(get_client_ip(request))
        serializer = serializers.RefreshRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        issued = services.refresh_session(serializer.validated_data["refresh"])
        return Response(
            {
                "access": issued.access,
                "refresh": issued.refresh,
                "access_expires_in": issued.access_expires_in,
                "refresh_expires_in": issued.refresh_expires_in,
            },
            headers={"Cache-Control": "no-store"},
        )


class LogoutView(APIView):
    @extend_schema(
        operation_id="auth_logout",
        tags=["Authentification"],
        summary="Se déconnecter (révoque l'appareil courant)",
        description=(
            "Révoque l'appareil de la session courante : son refresh ne marche plus et son access "
            "est refusé immédiatement. Les autres appareils ne sont pas touchés. 204 sans corps. "
            "Répéter l'appel avec le même access donne 401 (la session est déjà morte) : le client "
            "traite ce 401 comme « déjà déconnecté »."
        ),
        request=None,
        responses={
            204: OpenApiResponse(description="Appareil révoqué."),
            401: _error("Access absent, invalide, expiré ou appareil déjà révoqué."),
        },
    )
    def post(self, request: Request) -> Response:
        services.revoke_session(_user(request), _current_device_pk(request))
        return Response(status=status.HTTP_204_NO_CONTENT)


class DevicePagination(DefaultCursorPagination):
    schema_example_url = "http://api.example.org/api/v1/auth/devices/"


class DeviceListView(ListAPIView):
    serializer_class = serializers.DeviceSerializer
    pagination_class = DevicePagination

    def get_queryset(self) -> QuerySet[Device]:
        return selectors.devices_of(_user(self.request))

    def get_serializer_context(self) -> dict[str, Any]:
        context = dict(super().get_serializer_context())
        context["current_device_pk"] = _current_device_pk(self.request)
        return context

    @extend_schema(
        operation_id="auth_devices_list",
        tags=["Authentification"],
        summary="Lister mes appareils connectés",
        description=(
            "Appareils de l'utilisateur (révoqués compris), du plus récent au plus ancien, "
            "paginés par curseur. `id` est l'identifiant d'installation envoyé à la connexion. "
            "`last_login_at` est la dernière connexion par code de l'appareil, pas sa dernière "
            "activité : un renouvellement de session ne la change pas, pour qu'on ne puisse pas "
            "déduire de cette liste l'instant d'une rotation. Quand la connexion est antérieure à "
            "ce champ, c'est la date de création de l'appareil. `last_seen_at`, obsolète, porte la "
            "même valeur. "
            "Aucun jeton ni identifiant de jeton n'est jamais exposé."
        ),
        responses={200: serializers.DeviceSerializer(many=True)},
        examples=[
            OpenApiExample(
                "Appareil courant",
                value={
                    "id": "0b6f3c1e-8a52-4d0a-9c1b-2f7e5a4d9c11",
                    "name": "Tecno Spark",
                    "created_at": "2026-12-01T09:00:00Z",
                    "last_login_at": "2026-12-20T18:42:07Z",
                    "last_seen_at": "2026-12-20T18:42:07Z",
                    "revoked": False,
                    "is_current": True,
                },
                response_only=True,
                status_codes=["200"],
            ),
            OpenApiExample(
                "Appareil révoqué",
                value={
                    "id": "7d1c2a9e-3b4f-4e65-8a07-5c9d1e2f3a4b",
                    "name": "",
                    "created_at": "2026-11-02T09:00:00Z",
                    "last_login_at": "2026-11-20T08:15:31Z",
                    "last_seen_at": "2026-11-20T08:15:31Z",
                    "revoked": True,
                    "is_current": False,
                },
                response_only=True,
                status_codes=["200"],
            ),
        ],
    )
    def get(self, request: Request, *args: object, **kwargs: object) -> Response:
        return super().get(request, *args, **kwargs)


class DeviceRevokeView(APIView):
    @extend_schema(
        operation_id="auth_devices_revoke",
        tags=["Authentification"],
        summary="Déconnecter un de mes appareils",
        description=(
            "Révoque l'appareil `device_id` de l'utilisateur (depuis un autre appareil, ou "
            "l'appareil courant, ce qui équivaut à une déconnexion). Idempotent : 204 même si "
            "déjà révoqué. Un identifiant inconnu ou appartenant à un autre utilisateur donne le "
            "MÊME 404 `not_found` (aucune fuite d'existence)."
        ),
        parameters=[
            OpenApiParameter(
                name="device_id",
                type=OpenApiTypes.UUID,
                location=OpenApiParameter.PATH,
                description="`id` de l'appareil, tel que renvoyé par la liste.",
            )
        ],
        responses={
            204: OpenApiResponse(description="Appareil révoqué."),
            404: _error("Appareil introuvable (`not_found`)."),
        },
    )
    def delete(self, request: Request, device_id: str) -> Response:
        services.revoke_user_device(_user(request), device_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ profil (BE-015)
class MeView(APIView):
    """`/me` : toujours l'utilisateur authentifié, jamais un identifiant fourni par le client."""

    http_method_names = ["get", "patch", "delete", "head", "options"]
    throttle_classes: list = []

    @extend_schema(
        operation_id="me_retrieve",
        tags=["Profil"],
        summary="Lire mon profil",
        description="Profil de l'utilisateur connecté. Le numéro est masqué.",
        responses={200: serializers.ProfileSerializer, 401: _error("Session invalide.")},
        examples=[
            OpenApiExample(
                "Profil",
                value={
                    "id": 42,
                    "full_name": "Mariama Diallo",
                    "language": "fr",
                    "role": "client",
                    "phone_masked": "+224 ******56",
                    "marketing_consent": False,
                    "marketing_consent_at": None,
                    "legal": {
                        "published": True,
                        "pending": [{"document": "terms", "version": "2027-03-01"}],
                    },
                },
                response_only=True,
                status_codes=["200"],
            )
        ],
    )
    def get(self, request: Request) -> Response:
        return Response(serializers.ProfileSerializer(_user(request)).data)

    @extend_schema(
        operation_id="me_partial_update",
        tags=["Profil"],
        summary="Modifier mon profil (partiel)",
        description=(
            "Modifie `full_name` et/ou `language` ; les champs absents ne changent pas. Tout autre "
            "champ (`phone`, `role`, `id`, `marketing_consent`...) est refusé : 400 "
            "`validation_error` et RIEN n'est appliqué. Le consentement marketing se change par "
            "`PATCH /me/consents/`."
        ),
        request=serializers.ProfileUpdateSerializer,
        responses={
            200: serializers.ProfileSerializer,
            400: _error("Valeur ou champ invalide (`validation_error`)."),
            401: _error("Session invalide."),
        },
        examples=[
            OpenApiExample("Requête", value={"full_name": "Mariama Diallo"}, request_only=True),
            OpenApiExample(
                "Champ refusé",
                value={
                    "code": "validation_error",
                    "message": "Données invalides.",
                    "details": {"phone": ["Champ non modifiable ou inconnu."]},
                },
                response_only=True,
                status_codes=["400"],
            ),
        ],
    )
    def patch(self, request: Request) -> Response:
        serializer = serializers.ProfileUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = services.update_profile(_user(request), dict(serializer.validated_data))
        return Response(serializers.ProfileSerializer(user).data)

    @extend_schema(
        operation_id="me_delete",
        tags=["Profil"],
        summary="Supprimer mon compte (anonymisation)",
        description=(
            "Efface les données personnelles (numéro, nom, consentement), désactive le compte et "
            "révoque TOUTES les sessions : l'access et le refresh en cours cessent de marcher. "
            "Les données comptables liées (transactions, paiements, fidélité) sont conservées, "
            "rattachées à un compte anonyme. Irréversible. Le numéro peut ensuite créer un "
            "nouveau compte vierge. 204 sans corps ; rejouer l'appel donne 401."
        ),
        request=None,
        responses={
            204: OpenApiResponse(description="Compte anonymisé."),
            401: _error("Session."),
            409: _error("Dernier administrateur actif (`last_admin`)."),
        },
    )
    def delete(self, request: Request) -> Response:
        services.anonymize_account(_user(request))
        return Response(status=status.HTTP_204_NO_CONTENT)


class ConsentsView(APIView):
    http_method_names = ["get", "patch", "head", "options"]
    throttle_classes: list = []

    @staticmethod
    def _data(user: User) -> dict[str, Any]:
        return {
            "marketing": user.marketing_consent,
            "marketing_updated_at": user.marketing_consent_at,
        }

    @extend_schema(
        operation_id="me_consents_retrieve",
        tags=["Profil"],
        summary="Lire mes consentements",
        responses={200: serializers.ConsentsSerializer, 401: _error("Session invalide.")},
        examples=[
            OpenApiExample(
                "Par défaut",
                value={"marketing": False, "marketing_updated_at": None},
                response_only=True,
                status_codes=["200"],
            )
        ],
    )
    def get(self, request: Request) -> Response:
        return Response(serializers.ConsentsSerializer(self._data(_user(request))).data)

    @extend_schema(
        operation_id="me_consents_update",
        tags=["Profil"],
        summary="Accorder ou retirer le consentement marketing",
        description=(
            "Le consentement marketing est faux par défaut et ne change que par cet appel "
            "explicite (booléen JSON strict). `marketing_updated_at` n'est mis à jour que si la "
            "valeur change."
        ),
        request=serializers.ConsentsUpdateSerializer,
        responses={
            200: serializers.ConsentsSerializer,
            400: _error("Booléen absent ou invalide (`validation_error`)."),
            401: _error("Session invalide."),
        },
        examples=[OpenApiExample("Requête", value={"marketing": True}, request_only=True)],
    )
    def patch(self, request: Request) -> Response:
        serializer = serializers.ConsentsUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = services.set_marketing_consent(
            _user(request), serializer.validated_data["marketing"]
        )
        return Response(serializers.ConsentsSerializer(self._data(user)).data)


# ------------------------------------------------------------------ accords (BE-075)
_LEGAL_TAG = "Conditions et confidentialité"


class LegalVersionsView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="legal_versions",
        tags=[_LEGAL_TAG],
        summary="Versions en ligne des textes",
        description=(
            "Public, pour l'écran de connexion : une session présente est ignorée. Tant que "
            "`published` vaut `false`, rien n'est à demander."
        ),
        responses={
            200: serializers.LegalVersionsSerializer,
            429: _error("Quota dépassé (`rate_limited`)."),
        },
        examples=[
            OpenApiExample(
                "Rien de publié",
                value={
                    "published": False,
                    "terms_version": None,
                    "privacy_version": None,
                    "public_profile_version": None,
                },
                response_only=True,
                status_codes=["200"],
            )
        ],
    )
    def get(self, request: Request) -> Response:
        return Response(serializers.LegalVersionsSerializer(selectors.legal_versions()).data)


class LegalAcceptanceView(APIView):
    http_method_names = ["post", "options"]
    throttle_classes: list = []  # quota propre (service)

    @extend_schema(
        operation_id="me_legal_acceptances_create",
        tags=[_LEGAL_TAG],
        summary="Accepter les conditions et la politique de confidentialité",
        description=(
            "Enregistre l'accord aux documents EN ATTENTE (`legal.pending` de `GET /me/`), en une "
            "fois ou pas du tout : envoyer la version montrée de chacun. Rien n'est écrit pour un "
            "document déjà couvert, même cité. Seule la version en ligne est admise. Rejouable "
            "sans doublon : la première date est gardée. Un accord ne se modifie ni ne se retire "
            "par l'API. Quota : 20 demandes par heure (réglable), rejeux et refus compris."
        ),
        request=serializers.LegalAcceptanceRequestSerializer,
        responses={
            200: serializers.LegalStatusSerializer,
            400: _error("Champ absent, invalide ou inconnu (`validation_error`)."),
            401: _error("Session invalide."),
            403: _error("Compte désactivé entre-temps (`account_disabled`)."),
            409: _error(
                "`legal_not_published` : rien de publié. `legal_document_missing` : un document "
                "en attente manque. `legal_version_outdated` : sa version est inconnue ou "
                "dépassée. Dans ces deux cas `details` donne la version en ligne des documents "
                "concernés, par champ, et rien n'est enregistré."
            ),
            429: _error("Quota dépassé (`rate_limited`) ; voir l'en-tête `Retry-After`."),
        },
        examples=[
            OpenApiExample(
                "Requête",
                value={"terms_version": "2027-03-01", "privacy_version": "2027-03-01"},
                request_only=True,
            ),
            OpenApiExample(
                "Version dépassée",
                value={
                    "code": "legal_version_outdated",
                    "message": LegalVersionOutdatedError.message,
                    "details": {"terms_version": "2027-05-01"},
                },
                response_only=True,
                status_codes=["409"],
            ),
        ],
    )
    def post(self, request: Request) -> Response:
        user = _user(request)
        legal_services.enforce_acceptance_quota(user.pk)  # avant le corps : les refus comptent
        serializer = serializers.LegalAcceptanceRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        legal_services.accept_documents(user, **serializer.validated_data)
        return Response(serializers.LegalStatusSerializer(selectors.legal_status(user)).data)
