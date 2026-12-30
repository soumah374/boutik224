from django.urls import path

from .report_views import ReportCreateView

urlpatterns = [path("", ReportCreateView.as_view(), name="reports")]
