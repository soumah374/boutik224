from django.conf import settings
from django.contrib import admin
from django.urls import URLPattern, URLResolver, include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView

from apps.core.metrics import metrics_view

handler400 = "apps.core.api.error_views.bad_request"
handler404 = "apps.core.api.error_views.not_found"
handler500 = "apps.core.api.error_views.server_error"

urlpatterns: list[URLPattern | URLResolver] = [
    path("admin/", admin.site.urls),
    path("health/", include("apps.core.api.health_urls")),
    path("metrics", metrics_view, name="metrics"),  # convention Prometheus : sans slash final
    path("", include("apps.shops.api.public_urls")),
    path("api/v1/", include("apps.core.api.urls")),
    path("api/v1/auth/", include("apps.accounts.api.urls")),
    path("api/v1/me/", include("apps.accounts.api.me_urls")),
    path("api/v1/legal/", include("apps.accounts.api.legal_urls")),
    path("api/v1/me/push-token/", include("apps.core.notifications.api.urls")),
    path("api/v1/ref/", include("apps.referentials.api.urls")),
    path("api/v1/shops/", include("apps.shops.api.urls")),
    path("api/v1/shops/", include("apps.listings.api.shop_urls")),
    path("api/v1/media/", include("apps.listings.api.urls")),
    path("api/v1/listings/", include("apps.listings.api.listing_urls")),
    path("api/v1/search/", include("apps.search.api.urls")),
    path("api/v1/payments/", include("apps.payments.api.urls")),
    path("api/v1/reports/", include("apps.trust.api.report_urls")),
    path("api/v1/reviews/", include("apps.trust.api.review_urls")),
    path("api/v1/ambassadors/", include("apps.ambassadors.api.urls")),
    path("api/v1/backoffice/", include("apps.backoffice.api.urls")),
    path("api/v1/transactions/", include("apps.trust.api.urls")),
    path("api/v1/shops/", include("apps.trust.api.shop_urls")),
    path("api/v1/shops/", include("apps.loyalty.api.urls")),
]

# Absentes en prod (404) : la surface d'API n'est pas publiée.
if settings.API_DOCS_ENABLED:
    urlpatterns += [
        path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
        path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
        path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
    ]
