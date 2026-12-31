"""Suspension et recherche de comptes (BE-067). Équipe seulement."""

from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response

from apps.accounts import team_services
from apps.core.pagination import DefaultCursorPagination

from . import account_serializers as serializers
from .admin_base import DENIED, AdminView, actor_of, error_response
from .views import ModerationView

TAG = "Comptes"
_DENIED = {401: error_response("Non authentifié."), 403: error_response("Réservé à l'équipe.")}
_TARGET_ERRORS = {
    400: error_response("Corps invalide (`validation_error`)."),
    401: error_response("Non authentifié."),
    403: error_response(
        "Droits insuffisants, votre propre compte (`own_account`), ou compte d'un "
        "superutilisateur quand vous ne l'êtes pas (`superuser_required`)."
    ),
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


class TeamPagination(DefaultCursorPagination):
    schema_example_url = "http://api.example.org/api/v1/backoffice/team/"


_TEAM_ERRORS = {
    400: error_response("Corps invalide (`validation_error`)."),
    401: error_response("Non authentifié."),
    403: error_response(
        "Réservé aux administrateurs, votre propre compte (`own_account`), ou compte d'un "
        "superutilisateur quand vous ne l'êtes pas (`superuser_required`)."
    ),
    404: error_response("Compte inconnu, ou hors de l'équipe pour un retrait."),
}


class TeamView(AdminView):
    pagination_class = TeamPagination

    @extend_schema(
        operation_id="team_list",
        tags=[TAG],
        summary="Comptes internes",
        description="Modérateurs et administrateurs, suspendus compris.",
        responses={200: serializers.TeamMemberSerializer(many=True), **DENIED},
    )
    def get(self, request: Request) -> Response:
        paginator = self.pagination_class()
        page = paginator.paginate_queryset(team_services.team(), request, view=self)
        return paginator.get_paginated_response(
            serializers.TeamMemberSerializer(page, many=True).data
        )


class TeamMemberView(AdminView):
    @extend_schema(
        operation_id="team_set_role",
        tags=[TAG],
        summary="Nommer un membre ou changer son rôle",
        description=(
            "Le compte doit exister, être actif et avoir un numéro vérifié pour être nommé. Ses "
            "appareils sont révoqués. Rejouable."
        ),
        request=serializers.TeamRoleSerializer,
        responses={
            200: serializers.AccountSerializer,
            **_TEAM_ERRORS,
            409: error_response("`account_not_eligible`, `account_anonymized` ou `last_admin`."),
        },
    )
    def put(self, request: Request, account_id: int) -> Response:
        body = serializers.TeamRoleSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        team_services.set_team_role(actor_of(request), account_id, **body.validated_data)
        return account_response(account_id)


class TeamRemovalView(AdminView):
    @extend_schema(
        operation_id="team_remove",
        tags=[TAG],
        summary="Retirer un membre de l'équipe",
        description=(
            "Rend le rôle public (professionnel, ambassadeur ou client) : vitrine et profil sont "
            "conservés. Appareils révoqués."
        ),
        request=serializers.ReasonSerializer,
        responses={
            200: serializers.AccountSerializer,
            **_TEAM_ERRORS,
            409: error_response("`account_anonymized` ou `last_admin`."),
        },
    )
    def post(self, request: Request, account_id: int) -> Response:
        body = serializers.ReasonSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        team_services.remove_from_team(actor_of(request), account_id, **body.validated_data)
        return account_response(account_id)
