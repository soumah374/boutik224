"""Commandes de paiement (BE-045). Vues minces : la logique est dans `services.py`."""

import uuid
from typing import cast

from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core.client_ip import get_client_ip
from apps.core.pagination import DefaultCursorPagination

from .. import selectors, services
from ..errors import InvalidOrderError, OrderNotFoundError, ReceiptUnavailableError
from ..models import PaymentOrder
from . import schema, serializers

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


def _expired_if_due(order: PaymentOrder) -> PaymentOrder:
    """Expiration à la lecture : la réponse ne dépend pas du passage de la tâche."""
    if order.is_due():
        services.expire_due_orders(buyer_id=order.buyer_id, order_id=order.pk)
        order.refresh_from_db(fields=["status", "status_changed_at"])
    return order


def _own_order(request: Request, order_id: int) -> PaymentOrder:
    order = selectors.order_of(_user(request).pk, order_id)
    if order is None:
        raise OrderNotFoundError()
    return _expired_if_due(order)


class OrderPagination(DefaultCursorPagination):
    schema_example_url = "http://api.example.org/api/v1/payments/orders/"


class OrderListView(APIView):
    pagination_class = OrderPagination

    @schema.mine
    def get(self, request: Request) -> Response:
        buyer_id = _user(request).pk
        services.expire_due_orders(buyer_id=buyer_id)
        paginator = OrderPagination()
        page = paginator.paginate_queryset(selectors.orders_of(buyer_id), request, view=self)
        return paginator.get_paginated_response(serializers.OrderSerializer(page, many=True).data)

    @schema.create
    def post(self, request: Request) -> Response:
        key = _idempotency_key(request)
        body = serializers.OrderCreateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        order, created = services.create_order(
            _user(request), idempotency_key=key, **body.validated_data
        )
        return Response(
            serializers.OrderSerializer(_expired_if_due(order)).data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class OrderDetailView(APIView):
    @schema.retrieve
    def get(self, request: Request, order_id: int) -> Response:
        return Response(serializers.OrderSerializer(_own_order(request, order_id)).data)


class OrderReceiptView(APIView):
    @schema.receipt
    def get(self, request: Request, order_id: int) -> Response:
        order = _own_order(request, order_id)
        if order.receipt_number is None:
            raise ReceiptUnavailableError()
        return Response(serializers.ReceiptSerializer(order).data)


class OrderPayView(APIView):
    @schema.pay
    def post(self, request: Request, order_id: int) -> Response:
        body = serializers.PayRequestSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        order = services.pay_order(_user(request).pk, order_id, **body.validated_data)
        return Response(serializers.PaymentStartSerializer(order).data)


class WebhookView(APIView):
    """Notifications des opérateurs : publiques, authentifiées par leur jeton."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes: list = []  # l'opérateur ne doit pas être freiné par la limite anonyme

    @schema.webhook
    def post(self, request: Request, operator: str, reference: str) -> Response:
        return self._receive(request, operator, reference)

    @schema.webhook_put  # MTN MoMo annonce PUT et POST
    def put(self, request: Request, operator: str, reference: str) -> Response:
        return self._receive(request, operator, reference)

    def _receive(self, request: Request, operator: str, reference: str) -> Response:
        # Corps brut, lecture bornée avant toute analyse.
        body = request._request.read(services.WEBHOOK_MAX_BYTES + 1)
        services.handle_webhook(operator, reference, body, request.headers, get_client_ip(request))
        return Response({"status": "ok"})
