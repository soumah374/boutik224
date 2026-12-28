"""Commandes de paiement (BE-045). Vues minces : la logique est dans `services.py`."""

import uuid
from typing import cast

from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User

from .. import services
from ..errors import InvalidOrderError
from . import serializers

IDEMPOTENCY_HEADER = "Idempotency-Key"


def _user(request: Request) -> User:
    return cast(User, request.user)


def _idempotency_key(request: Request) -> uuid.UUID:
    """UUID exigé : la clé est conservée avec la commande, elle ne peut rien dire de personnel."""
    try:
        return uuid.UUID(request.headers.get(IDEMPOTENCY_HEADER, ""))
    except ValueError:
        raise InvalidOrderError(
            details={IDEMPOTENCY_HEADER: ["En-tête obligatoire, au format UUID."]}
        ) from None


class OrderListView(APIView):
    def post(self, request: Request) -> Response:
        key = _idempotency_key(request)
        body = serializers.OrderCreateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        order, created = services.create_order(
            _user(request), idempotency_key=key, **body.validated_data
        )
        return Response(
            serializers.OrderSerializer(order).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )
