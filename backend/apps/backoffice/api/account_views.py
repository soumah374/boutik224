"""Suspension et recherche de comptes (BE-067). Équipe seulement."""

from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response

from apps.accounts import team_services

from . import account_serializers as serializers
from .admin_base import actor_of, error_response
from .views import ModerationView

TAG = "Comptes"
_DENIED = {401: error_response("Non authentifié."), 403: error_response("Réservé à l'équipe.")}
_TARGET_ERRORS = {
    400: error_response("Corps invalide (`validation_error`)."),
    401: error_response("Non authentifié."),
    403: error_response("Droits insuffisants, ou votre propre compte (`own_account`)."),
    404: error_response("Compte inconnu, ou compte de l'équipe réservé aux administrateurs."),
}


def account_response(user_id: int) -> Response:
    card = team_services.account_card(user_id)
    return Response(serializers.AccountSerializer(card).data)


class AccountLookupView(ModerationView):
    @extend_schema(
        operation_id="accounts_lookup",
        tags=[TAG],
        summary="Retrouver un compte",
        description=(
            "Par identifiant, numéro ou vitrine (un seul critère). Le numéro passe dans le corps, "
            "jamais dans l'URL, et n'est jamais renvoyé. Les comptes de l'équipe ne sont visibles "
            "que des administrateurs. Quota par membre."
        ),
        request=serializers.AccountLookupSerializer,
        responses={
            200: serializers.AccountSerializer,
            400: error_response("Critère ou numéro invalide (`validation_error`)."),
            **_DENIED,
            404: error_response("Aucun compte visible pour ce critère."),
            429: error_response("Quota dépassé (`rate_limited`)."),
        },
    )
    def post(self, request: Request) -> Response:
        body = serializers.AccountLookupSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        user_id = team_services.find_account(actor_of(request), **body.validated_data)
        return account_response(user_id)


class SuspendView(ModerationView):
    @extend_schema(
        operation_id="accounts_suspend",
        tags=[TAG],
        summary="Suspendre un compte",
        description=(
            "Sessions et jetons d'accès coupés sur-le-champ, codes en attente détruits, boosts "
            "arrêtés. Aucun SMS : la personne l'apprend à sa prochaine connexion "
            "(`account_disabled`), sans le motif. Rejouable."
        ),
        request=serializers.ReasonSerializer,
        responses={
            200: serializers.AccountSerializer,
            **_TARGET_ERRORS,
            409: error_response("`last_admin` ou `account_anonymized`."),
        },
    )
    def post(self, request: Request, account_id: int) -> Response:
        body = serializers.ReasonSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        team_services.suspend_account(actor_of(request), account_id, **body.validated_data)
        return account_response(account_id)


class ReactivateView(ModerationView):
    @extend_schema(
        operation_id="accounts_reactivate",
        tags=[TAG],
        summary="Réactiver un compte suspendu",
        description="Les anciennes sessions restent fermées : la personne se reconnecte.",
        request=serializers.ReasonSerializer,
        responses={
            200: serializers.AccountSerializer,
            **_TARGET_ERRORS,
            409: error_response("Compte supprimé (`account_anonymized`) : jamais réactivable."),
        },
    )
    def post(self, request: Request, account_id: int) -> Response:
        body = serializers.ReasonSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        team_services.reactivate_account(actor_of(request), account_id, **body.validated_data)
        return account_response(account_id)
