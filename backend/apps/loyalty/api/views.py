"""Programme de fidélité d'une vitrine (BE-040). Vues minces : logique dans `services.py`."""

from typing import cast

from rest_framework import status
from rest_framework.permissions import AllowAny, BasePermission, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.shops import services as shop_services

from .. import selectors, services
from ..errors import NoActiveProgramError, ShopNotFoundError
from . import schema, serializers


def _user(request: Request) -> User:
    return cast(User, request.user)


class LoyaltyProgramView(APIView):
    def get_permissions(self) -> list[BasePermission]:
        return [AllowAny()] if self.request.method == "GET" else [IsAuthenticated()]

    @schema.retrieve
    def get(self, request: Request, shop_id: int) -> Response:
        shop = shop_services.shop_ref(shop_id)
        # Public si la vitrine l'est ; le propriétaire voit toujours le sien.
        if shop is None or (
            shop.status != shop_services.STATE_ACTIVE and shop.owner_id != request.user.pk
        ):
            raise ShopNotFoundError()
        version = selectors.active_terms(shop_id)
        if version is None:
            raise NoActiveProgramError()
        return Response(serializers.representation(version))

    @schema.create
    def post(self, request: Request, shop_id: int) -> Response:
        body = serializers.ProgramCreateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        version = services.create_program(_user(request), shop_id, **body.validated_data)
        return Response(serializers.representation(version), status=status.HTTP_201_CREATED)

    @schema.update
    def patch(self, request: Request, shop_id: int) -> Response:
        body = serializers.ProgramUpdateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        version = services.update_program(_user(request), shop_id, **body.validated_data)
        return Response(serializers.representation(version))

    @schema.stop
    def delete(self, request: Request, shop_id: int) -> Response:
        services.stop_program(_user(request), shop_id)
        return Response(status=status.HTTP_204_NO_CONTENT)
