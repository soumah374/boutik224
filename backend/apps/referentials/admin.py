from django.contrib import admin
from django.contrib.gis.admin import GISModelAdmin

from .models import Category, Commune, Quartier, Trade


@admin.register(Commune, Quartier)
class GeoReferenceAdmin(GISModelAdmin):
    list_display = ("name", "code", "position", "is_active")
    search_fields = ("name", "code")


@admin.register(Category, Trade)
class ReferenceAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "position", "is_active")
    search_fields = ("name", "code")
