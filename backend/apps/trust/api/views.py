"""Transactions (BE-032, BE-033). Vues minces : la logique est dans `services.py`."""

from typing import cast

from django.http import Http404
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core.pagination import DefaultCursorPagination
from apps.shops import services as shop_services

from .. import selectors, services
from ..errors import NotShopOwnerError
from . import schema, serializers


def _user(request: Request) -> User:
    return cast(User, request.user)


class TransactionPagination(DefaultCursorPagination):
    schema_example_url = "http://api.example.org/api/v1/transactions/"


class ShopTransactionPagination(DefaultCursorPagination):
    schema_example_url = "http://api.example.org/api/v1/shops/7/transactions/"


class TransactionListCreateView(APIView):
    pagination_class = TransactionPagination

    @schema.mine
    def get(self, request: Request) -> Response:
        paginator = TransactionPagination()
        queryset = selectors.transactions_of_client(_user(request).pk)
        page = paginator.paginate_queryset(queryset, request, view=self)
        return paginator.get_paginated_response(serializers.client_representation(list(page or [])))

    @schema.create
    def post(self, request: Request) -> Response:
        body = serializers.QrScanSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        created = services.confirm_by_qr(_user(request), body.validated_data["qr_token"])
        return Response(
            serializers.client_representation([created])[0], status=status.HTTP_201_CREATED
        )


class ShopTransactionListView(APIView):
    pagination_class = ShopTransactionPagination

    @schema.shop_transactions
    def get(self, request: Request, shop_id: int) -> Response:
        shop = shop_services.shop_ref(shop_id)
        if shop is None:
            raise Http404
        if shop.owner_id != _user(request).pk:
            # Un tiers n'apprend rien d'une vitrine non publique.
            if shop.status != shop_services.STATE_ACTIVE:
                raise Http404
            raise NotShopOwnerError()
        paginator = ShopTransactionPagination()
        page = paginator.paginate_queryset(
            selectors.transactions_of_shop(shop_id), request, view=self
        )
        items = serializers.ShopTransactionSerializer(page, many=True).data
        return paginator.get_paginated_response(items)

    @schema.initiate
    def post(self, request: Request, shop_id: int) -> Response:
        body = serializers.SmsInitiateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        created = services.initiate_by_sms(_user(request), shop_id, body.validated_data["phone"])
        return Response(
            serializers.PendingTransactionSerializer(created).data, status=status.HTTP_201_CREATED
        )


class ShopTransactionConfirmView(APIView):
    @schema.confirm
    def post(self, request: Request, shop_id: int, transaction_id: int) -> Response:
        body = serializers.SmsCodeSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        confirmed = services.confirm_by_code(
            _user(request), shop_id, transaction_id, body.validated_data["code"]
        )
        return Response(serializers.ShopTransactionSerializer(confirmed).data)


class TransactionDisputeView(APIView):
    @schema.dispute
    def post(self, request: Request, transaction_id: int) -> Response:
        body = serializers.DisputeRequestSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        dispute = services.open_dispute(
            _user(request), transaction_id, body.validated_data["reason"]
        )
        return Response(serializers.DisputeSerializer(dispute).data, status=status.HTTP_201_CREATED)
