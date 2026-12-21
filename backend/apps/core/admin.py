from __future__ import annotations

from typing import Any

from django.contrib import admin
from django.http import HttpRequest

from .models import SmsLog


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
