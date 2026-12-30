from django.urls import path, register_converter

from . import views
from .serializers import CONTENT_TARGETS


class ContentTargetConverter:
    regex = "|".join(value for value, _ in CONTENT_TARGETS)

    def to_python(self, value: str) -> str:
        return value

    def to_url(self, value: str) -> str:
        return value


register_converter(ContentTargetConverter, "content_target")

urlpatterns = [
    path("moderation/reports/", views.ReportQueueView.as_view(), name="moderation-reports"),
    path(
        "moderation/contents/<content_target:target>/<int:target_id>/",
        views.ContentView.as_view(),
        name="moderation-content",
    ),
    path("moderation/actions/", views.ActionsView.as_view(), name="moderation-actions"),
    path("moderation/disputes/", views.DisputeQueueView.as_view(), name="moderation-disputes"),
    path(
        "moderation/disputes/<int:dispute_id>/decision/",
        views.DisputeDecisionView.as_view(),
        name="moderation-dispute-decision",
    ),
]
