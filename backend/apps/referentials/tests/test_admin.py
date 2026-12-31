"""L'administration Django ne contourne ni la trace ni les règles du back-office (BE-062)."""

import pytest
from django.contrib import admin
from django.test import RequestFactory

from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from apps.referentials.models import Category, Commune, Quartier, Trade


@pytest.mark.django_db
@pytest.mark.parametrize("model", [Commune, Quartier, Category, Trade])
def test_the_django_admin_only_reads_the_referentials(model):
    request = RequestFactory().get("/admin/")
    request.user = UserFactory(role=User.Role.ADMIN, is_staff=True, is_superuser=True)
    model_admin = admin.site._registry[model]

    assert model_admin.has_view_permission(request)
    assert not model_admin.has_add_permission(request)
    assert not model_admin.has_change_permission(request)
    assert not model_admin.has_delete_permission(request)
