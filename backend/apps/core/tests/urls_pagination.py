"""URLconf de test : liste paginée exposée sous /events/ (tests de pagination)."""

from django.urls import path
from rest_framework.generics import ListAPIView
from rest_framework.permissions import AllowAny
from rest_framework.serializers import ModelSerializer

from apps.core.models import OutboxEvent


class _Serializer(ModelSerializer):
    class Meta:
        model = OutboxEvent
        fields = ["id", "event_type"]


class EventList(ListAPIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []
    queryset = OutboxEvent.objects.all()
    serializer_class = _Serializer


urlpatterns = [path("events/", EventList.as_view())]
