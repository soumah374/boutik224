"""Opérateurs de paiement disponibles. Un opérateur sans configuration complète est absent."""

from .base import (
    InitiationRequest,
    InitiationResult,
    PaymentProvider,
    PaymentReport,
    PaymentState,
    ProviderError,
    ProviderRejected,
    ProviderUncertain,
    WebhookSignatureError,
    WebhookUnreadableError,
)
from .orange_money import OrangeMoneyProvider

_PROVIDERS = {OrangeMoneyProvider.operator: OrangeMoneyProvider}


def get_provider(operator: str) -> PaymentProvider | None:
    provider = _PROVIDERS.get(operator)
    if provider is None or not provider.is_configured():
        return None
    return provider()


__all__ = [
    "InitiationRequest",
    "InitiationResult",
    "PaymentProvider",
    "PaymentReport",
    "PaymentState",
    "ProviderError",
    "ProviderRejected",
    "ProviderUncertain",
    "WebhookSignatureError",
    "WebhookUnreadableError",
    "get_provider",
]
