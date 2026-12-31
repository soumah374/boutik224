"""Annonces (BE-024, F-20). Vues minces : la logique est dans `listing_services.py`."""

from typing import Any, cast

from django.db.models import QuerySet
from django.http import Http404
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core.pagination import DefaultCursorPagination
from apps.shops import services as shop_services

from .. import listing_selectors as selectors
from .. import listing_services as services
from ..models import Listing
from . import listing_schema as schema
from . import listing_serializers as serializers


def _user(request: Request) -> User:
    return cast(User, request.user)


def _listing_or_404(listing_id: int) -> Listing:
    listing = selectors.get_listing(listing_id)
    if listing is None:
        raise Http404
    return listing


class ListingPagination(DefaultCursorPagination):
    schema_example_url = "http://api.example.org/api/v1/listings/mine/"


def _page(view: APIView, request: Request, queryset: QuerySet[Listing]) -> Response:
    paginator = ListingPagination()
    page = paginator.paginate_queryset(queryset, request, view=view)
    items = serializers.serialize_listings(list(page or []), request.user.pk)
    return paginator.get_paginated_response(items)


def _represent(request: Request, listing_id: int) -> dict[str, Any]:
    listing = _listing_or_404(listing_id)
    return serializers.serialize_listings([listing], request.user.pk)[0]


class ListingCreateView(APIView):
    @schema.create
    def post(self, request: Request) -> Response:
        body = serializers.ListingCreateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        listing = services.create_listing(_user(request), **body.validated_data)
        return Response(_represent(request, listing.pk), status=status.HTTP_201_CREATED)


class MyListingsView(APIView):
    pagination_class = ListingPagination

    @schema.mine
    def get(self, request: Request) -> Response:
        query = serializers.MyListingsQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        queryset = selectors.listings_of_owner(
            _user(request).pk, query.validated_data.get("status")
        )
        return _page(self, request, queryset)


class ShopListingsView(APIView):
    permission_classes = [AllowAny]
    pagination_class = ListingPagination

    @schema.shop_listings
    def get(self, request: Request, shop_id: int) -> Response:
        shop = shop_services.shop_ref(shop_id)
        if shop is None:
            raise Http404
        is_owner = request.user.is_authenticated and shop.owner_id == request.user.pk
        if not shop.is_public and not is_owner:
            raise Http404
        return _page(self, request, selectors.public_state_listings(shop_id))


class ListingDetailView(APIView):
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def get_permissions(self) -> list[Any]:
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [AllowAny()]
        return [IsAuthenticated()]

    @schema.retrieve
    def get(self, request: Request, listing_id: int) -> Response:
        listing = _listing_or_404(listing_id)
        is_owner = request.user.is_authenticated and listing.shop.owner_id == request.user.pk
        if not is_owner and not selectors.is_public(listing):
            raise Http404
        return Response(serializers.serialize_listings([listing], request.user.pk)[0])

    @schema.update
    def patch(self, request: Request, listing_id: int) -> Response:
        listing = _listing_or_404(listing_id)
        services.ensure_can_manage(_user(request), listing)  # avant le corps : rien ne filtre
        body = serializers.ListingUpdateSerializer(
            data=request.data, partial=True, context={"listing": listing}
        )
        body.is_valid(raise_exception=True)
        services.update_listing(_user(request), listing_id, **body.validated_data)
        return Response(_represent(request, listing_id))

    @schema.delete
    def delete(self, request: Request, listing_id: int) -> Response:
        services.delete_listing(_user(request), listing_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ListingPublishView(APIView):
    @schema.publish
    def post(self, request: Request, listing_id: int) -> Response:
        services.publish_listing(_user(request), listing_id)
        return Response(_represent(request, listing_id))


class ListingSoldView(APIView):
    @schema.sold
    def post(self, request: Request, listing_id: int) -> Response:
        services.mark_sold(_user(request), listing_id)
        return Response(_represent(request, listing_id))


class ListingCancelPublicationView(APIView):
    @schema.cancel_publication
    def post(self, request: Request, listing_id: int) -> Response:
        services.cancel_publication(_user(request), listing_id)
        return Response(_represent(request, listing_id))


class ListingArchiveView(APIView):
    @schema.archive
    def post(self, request: Request, listing_id: int) -> Response:
        services.archive_listing(_user(request), listing_id)
        return Response(_represent(request, listing_id))
