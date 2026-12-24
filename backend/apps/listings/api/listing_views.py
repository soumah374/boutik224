"""Annonces (BE-024, F-20). Vues minces : la logique est dans `listing_services.py`."""

from typing import Any, cast

from django.http import Http404
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User

from .. import listing_selectors as selectors
from .. import listing_services as services
from ..models import Listing
from . import listing_serializers as serializers


def _user(request: Request) -> User:
    return cast(User, request.user)


def _listing_or_404(listing_id: int) -> Listing:
    listing = selectors.get_listing(listing_id)
    if listing is None:
        raise Http404
    return listing


def _represent(listing_id: int) -> dict[str, Any]:
    return serializers.serialize_listings([_listing_or_404(listing_id)])[0]


class ListingCreateView(APIView):
    def post(self, request: Request) -> Response:
        body = serializers.ListingCreateSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        listing = services.create_listing(_user(request), **body.validated_data)
        return Response(_represent(listing.pk), status=status.HTTP_201_CREATED)


class ListingDetailView(APIView):
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def get_permissions(self) -> list[Any]:
        if self.request.method in ("GET", "HEAD", "OPTIONS"):
            return [AllowAny()]
        return [IsAuthenticated()]

    def get(self, request: Request, listing_id: int) -> Response:
        listing = _listing_or_404(listing_id)
        is_owner = request.user.is_authenticated and listing.shop.owner_id == request.user.pk
        if not is_owner and not selectors.is_public(listing):
            raise Http404
        return Response(serializers.serialize_listings([listing])[0])

    def patch(self, request: Request, listing_id: int) -> Response:
        listing = _listing_or_404(listing_id)
        services.ensure_can_manage(_user(request), listing)  # avant le corps : rien ne filtre
        body = serializers.ListingUpdateSerializer(data=request.data, partial=True)
        body.is_valid(raise_exception=True)
        services.update_listing(_user(request), listing_id, **body.validated_data)
        return Response(_represent(listing_id))

    def delete(self, request: Request, listing_id: int) -> Response:
        services.delete_listing(_user(request), listing_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ListingPublishView(APIView):
    def post(self, request: Request, listing_id: int) -> Response:
        services.publish_listing(_user(request), listing_id)
        return Response(_represent(listing_id))


class ListingSoldView(APIView):
    def post(self, request: Request, listing_id: int) -> Response:
        services.mark_sold(_user(request), listing_id)
        return Response(_represent(listing_id))


class ListingCancelPublicationView(APIView):
    def post(self, request: Request, listing_id: int) -> Response:
        services.cancel_publication(_user(request), listing_id)
        return Response(_represent(listing_id))


class ListingArchiveView(APIView):
    def post(self, request: Request, listing_id: int) -> Response:
        services.archive_listing(_user(request), listing_id)
        return Response(_represent(listing_id))
