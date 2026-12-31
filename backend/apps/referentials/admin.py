from django.contrib import admin
from django.contrib.gis.admin import GISModelAdmin
from django.http import HttpRequest

from .models import Category, Commune, Quartier, Trade


class ReadOnlyAdmin(admin.ModelAdmin):
    """Lecture seule : les écritures passent par l'API du back-office (BE-062), qui les trace,
    garde `code` fixe et refuse de supprimer un élément utilisé."""

    def has_add_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: object = None) -> bool:
        return False


@admin.register(Commune, Quartier)
class GeoReferenceAdmin(ReadOnlyAdmin, GISModelAdmin):
    list_display = ("name", "code", "position", "is_active")
    search_fields = ("name", "code")


@admin.register(Category, Trade)
class ReferenceAdmin(ReadOnlyAdmin):
    list_display = ("name", "code", "position", "is_active")
    search_fields = ("name", "code")
