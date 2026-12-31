"""Consommateurs d'événements de la fidélité."""

from typing import Any

from apps.core import parameters
from apps.core.events import register_handler
from apps.core.notifications.services import notify

from . import balance_services, cards, credit_services, reward_services, services, tasks
from .models import Reward


@register_handler("account.anonymized")
def on_account_anonymized(event_id: str, payload: dict[str, Any]) -> None:
    """RGPD, filet de sécurité : le programme est déjà effacé dans la transaction de suppression."""
    services.erase_owner_program(int(payload["user_id"]))


@register_handler("transaction.confirmed")
def on_transaction_confirmed(event_id: str, payload: dict[str, Any]) -> None:
    transaction_id = int(payload["transaction_id"])
    credit_services.credit_visit(transaction_id)
    balance_services.forget_unless_credited(transaction_id)


@register_handler("transaction.cancelled")
def on_transaction_cancelled(event_id: str, payload: dict[str, Any]) -> None:
    transaction_id = int(payload["transaction_id"])
    credit_services.withdraw_visit(transaction_id)
    balance_services.forget_unless_credited(transaction_id)


@register_handler("transaction.client_linked")
def on_client_linked(event_id: str, payload: dict[str, Any]) -> None:
    credit_services.link_client(int(payload["transaction_id"]))


def _tell_client(
    payload: dict[str, Any], template: str, context: dict[str, int | str] | None = None
) -> None:
    """Une fois par récompense et par message ; rien sans compte."""
    if payload["client_id"] is not None:
        key = f"{template}:{payload['reward_id']}"
        notify(int(payload["client_id"]), template, context or {}, key)


def _validity_days(reward_id: int) -> int:
    """Celle de la récompense ; la valeur courante si sa carte a disparu entre-temps."""
    validity = parameters.schedule(parameters.REWARD_VALIDITY)
    found = Reward.objects.filter(pk=reward_id).values_list("unlocked_at", flat=True).first()
    if found is None:
        return parameters.current_days(parameters.REWARD_VALIDITY)
    return validity.at(found).days


@register_handler(cards.EVENT_UNLOCKED)
def on_reward_unlocked(event_id: str, payload: dict[str, Any]) -> None:
    days = _validity_days(int(payload["reward_id"]))
    _tell_client(payload, "reward_unlocked", {"days": days})


@register_handler(reward_services.EVENT_USED)
def on_reward_used(event_id: str, payload: dict[str, Any]) -> None:
    _tell_client(payload, "reward_used")


@register_handler(credit_services.EVENT_CREDITED)
def on_visit_credited(event_id: str, payload: dict[str, Any]) -> None:
    credit_id = int(payload["credit_id"])
    if balance_services.announce(credit_id):
        tasks.send_balance_sms.delay(credit_id)  # appel réseau : hors du traitement des événements
