"""Authentification des requêtes par access JWT lié à un appareil.

Choix : la validité de l'appareil est vérifiée À CHAQUE REQUÊTE (révocation immédiate des access).
Coût : une seule requête SQL (appareil + utilisateur par jointure), qui remplace la lecture de
l'utilisateur de simplejwt. Pas de cache : un cache (même de quelques secondes) retarderait la
déconnexion et la révocation à distance, et c'est précisément ce que ce contrôle apporte.
"""

from __future__ import annotations

from typing import Any

from drf_spectacular.extensions import OpenApiAuthenticationExtension
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import Token

from .models import Device, User
from .tokens import DEVICE_CLAIM


def _claim_as_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


# Même code et même message que `/auth/refresh/` : tout jeton refusé est indiscernable (expiré,
# révoqué, forgé, mal typé, compte inactif). L'absence d'en-tête reste `not_authenticated` (DRF).
# (errors.InvalidTokenError n'est pas importable ici : import circulaire avec core.exceptions.)
SESSION_INVALID_CODE = "invalid_token"
SESSION_INVALID_MESSAGE = "Session invalide ou expirée. Reconnectez-vous."


class DeviceJWTAuthentication(JWTAuthentication):
    def get_validated_token(self, raw_token: bytes) -> Token:
        """Jeton illisible, expiré ou mal typé : erreur au format unique (simplejwt imbrique)."""
        try:
            return super().get_validated_token(raw_token)
        except InvalidToken:
            raise AuthenticationFailed(SESSION_INVALID_MESSAGE, code=SESSION_INVALID_CODE) from None

    def get_user(self, validated_token: Token) -> User:  # type: ignore[override]
        device_pk = _claim_as_int(validated_token.get(DEVICE_CLAIM))
        user_pk = _claim_as_int(validated_token.get(api_settings.USER_ID_CLAIM))
        device = None
        if device_pk is not None and user_pk is not None:
            device = (
                Device.objects.select_related("user")
                .filter(pk=device_pk, user_id=user_pk, revoked_at__isnull=True)
                .first()
            )
        if device is None or not device.user.is_active:
            raise AuthenticationFailed(SESSION_INVALID_MESSAGE, code=SESSION_INVALID_CODE)
        return device.user


class DeviceJWTAuthenticationScheme(OpenApiAuthenticationExtension):
    """Déclare le schéma de sécurité `bearerAuth` (JWT d'accès) dans le contrat OpenAPI."""

    target_class = "apps.accounts.authentication.DeviceJWTAuthentication"
    name = "bearerAuth"

    def get_security_definition(self, auto_schema: Any) -> dict[str, Any]:
        return {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
            "description": (
                "JWT d'accès obtenu par `POST /auth/verify/` ou `/auth/refresh/` : "
                "`Authorization: Bearer <access>`. Refusé dès que l'appareil est révoqué."
            ),
        }
