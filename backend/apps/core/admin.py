from __future__ import annotations

from typing import Any

from django.contrib import admin, messages
from django.db.models import QuerySet
from django.http import HttpRequest

from .models import FailedEvent, SmsLog
from .services import replay_failed_events


@admin.register(SmsLog)
class SmsLogAdmin(admin.ModelAdmin):
    """Journal des envois de SMS en lecture seule (aucun texte, code ni numéro en clair)."""

    list_display = ("created_at", "purpose", "provider", "status", "recipient_hint", "error_type")
    list_filter = ("status", "purpose", "provider")
    search_fields = ("provider_message_id",)
    date_hierarchy = "created_at"

    def get_readonly_fields(self, request: HttpRequest, obj: SmsLog | None = None) -> list[str]:
        return [field.name for field in self.model._meta.fields]

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False


@admin.register(FailedEvent)
class FailedEventAdmin(admin.ModelAdmin):
    """Handlers en échec : consultation (lecture seule) et rejeu des échecs définitifs."""

    list_display = ("updated_at", "event_type", "consumer", "status", "attempts", "last_error")
    list_filter = ("status", "event_type")
    search_fields = ("event_id", "consumer")
    actions = ["replay"]

    def get_readonly_fields(
        self, request: HttpRequest, obj: FailedEvent | None = None
    ) -> list[str]:
        return [field.name for field in self.model._meta.fields]

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    @admin.action(description="Rejouer les échecs définitifs sélectionnés", permissions=["change"])
    def replay(self, request: HttpRequest, queryset: QuerySet[FailedEvent]) -> None:
        failed = queryset.filter(status=FailedEvent.Status.FAILED)
        # Trace dans le journal d'audit (BE-067), lu depuis l'historique de l'admin.
        for item in failed:
            self.log_change(request, item, "Rejeu demandé.")
        replayed, unscheduled = replay_failed_events(failed)
        self.message_user(request, f"{replayed} événement(s) rejoué(s).", messages.SUCCESS)
        if unscheduled:
            self.message_user(
                request,
                f"{unscheduled} rejeu(x) non planifié(s) : broker indisponible, à relancer.",
                messages.ERROR,
            )
