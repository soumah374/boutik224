"""Opérateurs de paiement disponibles. Un opérateur sans configuration complète est absent."""

from .base import (
    InitiationRequest,
    InitiationResult,
    PaymentProvider,
    PaymentReport,
    PaymentState,
    ProviderError,
    ProviderOrderRefused,
    ProviderRejected,
    ProviderUncertain,
    WebhookUnreadableError,
)
from .mtn_momo import MtnMomoProvider
from .orange_money import OrangeMoneyProvider

_PROVIDERS: dict[str, type[OrangeMoneyProvider] | type[MtnMomoProvider]] = {
    OrangeMoneyProvider.operator: OrangeMoneyProvider,
    MtnMomoProvider.operator: MtnMomoProvider,
}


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
    "ProviderOrderRefused",
    "ProviderRejected",
    "ProviderUncertain",
    "WebhookUnreadableError",
    "get_provider",
]
