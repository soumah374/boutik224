"""Décisions de modération (BE-063).

L'état du contenu change dans son module ; la trace et l'événement sont écrits dans la même
transaction. Le message à l'auteur part de l'événement : l'écrire ici verrouillerait son compte
après son contenu, à l'inverse de la suppression de compte (interblocage).
"""

from collections.abc import Callable

from django.db import transaction

from apps.accounts.models import User
from apps.core.outbox import publish_event
from apps.listings import listing_services
from apps.shops import services as shop_services
from apps.trust import report_services
from apps.trust import services as trust_services
from apps.trust.models import Dispute

from . import selectors
from .errors import ContentNotFoundError, NothingToDecideError, OwnContentError
from .models import ModerationAction

ACTION_TAKEN = "moderation.action_taken"
EVENT_VERSION = 1
NOTE_MAX_LENGTH = 500

Target = ModerationAction.Target
Action = ModerationAction.Action

# Cibles et actions admises par la route des contenus ; une contestation a la sienne.
CONTENT_ACTIONS: dict[str, frozenset[str]] = {
    Target.REVIEW: frozenset({Action.HIDE, Action.RESTORE, Action.KEEP}),
    Target.LISTING: frozenset({Action.SUSPEND, Action.RESTORE, Action.KEEP}),
    Target.SHOP: frozenset({Action.SUSPEND, Action.RESTORE, Action.KEEP}),
}
REMOVALS = frozenset({Action.HIDE, Action.SUSPEND})

_CHANGES: dict[tuple[str, str], Callable[[int], object]] = {
    (Target.LISTING, Action.SUSPEND): listing_services.suspend_listing,
    (Target.LISTING, Action.RESTORE): listing_services.reinstate_listing,
    (Target.SHOP, Action.SUSPEND): shop_services.suspend_shop,
    (Target.SHOP, Action.RESTORE): shop_services.reinstate_shop,
}
_REVIEW_CHANGES: dict[str, Callable[[User, int], object]] = {
    Action.HIDE: report_services.hide_review,
    Action.RESTORE: report_services.restore_review,
    Action.KEEP: report_services.keep_review,
}


def is_moderator(user: User) -> bool:
    return user.is_active and user.is_staff and user.role in User.STAFF_ROLES


@transaction.atomic
def moderate(
    moderator: User, target: str, target_id: int, action: str, *, note: str, reason: str = ""
) -> ModerationAction:
    """Applique une décision à un avis, une annonce ou une vitrine, et la trace."""
    content = selectors.contents([(target, target_id)]).get((target, target_id))
    if content is None and action != Action.KEEP:
        raise ContentNotFoundError()
    if content is not None and content.author_id == moderator.pk:
        raise OwnContentError()
    if content is not None and shop_owner(content.shop_id) == moderator.pk:
        raise OwnContentError()
    _apply(moderator, target, target_id, action, vanished=content is None)
    author_id = None if content is None else content.author_id
    return _trace(moderator, target, target_id, action, author_id, note=note, reason=reason)


def shop_owner(shop_id: int) -> int | None:
    shop = shop_services.shop_ref(shop_id)
    return None if shop is None else shop.owner_id


def _apply(moderator: User, target: str, target_id: int, action: str, *, vanished: bool) -> None:
    if target == Target.REVIEW:
        _REVIEW_CHANGES[action](moderator, target_id)
    elif action == Action.KEEP:
        closed = report_services.dismiss_reports(moderator, target, target_id, vanished=vanished)
        if not closed:
            raise NothingToDecideError()
    else:
        _CHANGES[target, action](target_id)
        if action == Action.SUSPEND:
            report_services.settle_reports(moderator, target, target_id, upheld=True)


@transaction.atomic
def decide_dispute(moderator: User, dispute_id: int, *, accepted: bool, note: str) -> Dispute:
    dispute = trust_services.decide_dispute(dispute_id, accepted=accepted, moderator=moderator)
    subject = dispute.transaction
    if moderator.pk in (subject.client_id, shop_owner(subject.shop_id)):
        raise OwnContentError()  # annule aussi la décision ci-dessus
    action = Action.ACCEPT if accepted else Action.REJECT
    _trace(moderator, Target.DISPUTE, dispute_id, action, subject.client_id, note=note)
    return dispute


def _trace(
    moderator: User,
    target: str,
    target_id: int,
    action: str,
    author_id: int | None,
    *,
    note: str,
    reason: str = "",
) -> ModerationAction:
    trace = ModerationAction.objects.create(
        moderator=moderator,
        target=target,
        target_id=target_id,
        action=action,
        reason=reason if action in REMOVALS else "",
        note=note,
    )
    publish_event(
        ACTION_TAKEN, {"version": EVENT_VERSION, "action_id": trace.pk, "author_id": author_id}
    )
    return trace
