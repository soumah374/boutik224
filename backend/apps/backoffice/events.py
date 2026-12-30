"""Consommateurs d'événements du back-office."""

from typing import Any

from apps.core.events import register_handler
from apps.core.notifications.services import notify

from .models import ModerationAction
from .services import ACTION_TAKEN

Target = ModerationAction.Target
Action = ModerationAction.Action

# « Garder » ne change rien pour l'auteur : aucun message.
TEMPLATES: dict[tuple[str, str], str] = {
    (Target.REVIEW, Action.HIDE): "review_hidden",
    (Target.REVIEW, Action.RESTORE): "review_restored",
    (Target.LISTING, Action.SUSPEND): "listing_suspended",
    (Target.LISTING, Action.RESTORE): "listing_restored",
    (Target.SHOP, Action.SUSPEND): "shop_suspended",
    (Target.SHOP, Action.RESTORE): "shop_restored",
    (Target.DISPUTE, Action.ACCEPT): "dispute_accepted",
    (Target.DISPUTE, Action.REJECT): "dispute_rejected",
}


@register_handler(ACTION_TAKEN)
def on_action_taken(event_id: str, payload: dict[str, Any]) -> None:
    """Prévient l'auteur, une seule fois par décision."""
    trace = ModerationAction.objects.get(pk=int(payload["action_id"]))
    template = TEMPLATES.get((trace.target, trace.action))
    author_id = payload["author_id"]
    if template is None or author_id is None:
        return
    context: dict[str, int | str] = {"reason": trace.reason} if trace.reason else {}
    notify(int(author_id), template, context, f"moderation:{trace.pk}")
