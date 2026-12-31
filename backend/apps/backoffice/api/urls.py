from django.urls import path, register_converter

from . import (
    account_views,
    dashboard_views,
    journal_views,
    referential_views,
    settings_views,
    views,
)
from .serializers import CONTENT_TARGETS


class ContentTargetConverter:
    regex = "|".join(value for value, _ in CONTENT_TARGETS)

    def to_python(self, value: str) -> str:
        return value

    def to_url(self, value: str) -> str:
        return value


register_converter(ContentTargetConverter, "content_target")

urlpatterns = [
    path("dashboard/", dashboard_views.AdminDashboardView.as_view(), name="backoffice-dashboard"),
    path("accounts/lookup/", account_views.AccountLookupView.as_view(), name="accounts-lookup"),
    path(
        "accounts/<int:account_id>/suspend/",
        account_views.SuspendView.as_view(),
        name="accounts-suspend",
    ),
    path(
        "accounts/<int:account_id>/reactivate/",
        account_views.ReactivateView.as_view(),
        name="accounts-reactivate",
    ),
    path("team/", account_views.TeamView.as_view(), name="team"),
    path("team/<int:account_id>/", account_views.TeamMemberView.as_view(), name="team-member"),
    path(
        "team/<int:account_id>/remove/",
        account_views.TeamRemovalView.as_view(),
        name="team-removal",
    ),
    path("journal/", journal_views.JournalView.as_view(), name="journal"),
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
    path("settings/tariffs/", settings_views.TariffsView.as_view(), name="settings-tariffs"),
    path(
        "settings/tariffs/<int:tariff_id>/withdraw/",
        settings_views.TariffWithdrawView.as_view(),
        name="settings-tariff-withdraw",
    ),
    path("settings/durations/", settings_views.DurationsView.as_view(), name="settings-durations"),
    path(
        "settings/durations/<slug:key>/",
        settings_views.DurationView.as_view(),
        name="settings-duration",
    ),
    path("settings/changes/", settings_views.SettingChangesView.as_view(), name="settings-changes"),
]

urlpatterns.append(
    path(
        "referentials/changes/",
        referential_views.ReferentialChangesView.as_view(),
        name="referential-changes",
    )
)
for _plural, _views in referential_views.VIEWS.items():
    _base = f"referentials/{_plural}/"
    urlpatterns += [
        path(_base, _views["list"].as_view(), name=f"referential-{_plural}"),
        path(f"{_base}<slug:code>/", _views["item"].as_view(), name=f"referential-{_plural}-item"),
        *(
            path(
                f"{_base}<slug:code>/{verb}/",
                _views[verb].as_view(),
                name=f"referential-{_plural}-{verb}",
            )
            for verb in ("deactivate", "reactivate")
        ),
    ]
