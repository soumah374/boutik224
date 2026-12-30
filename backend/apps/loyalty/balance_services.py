"""Solde envoyé au client après chaque passage crédité (BE-043).

Avec un compte : notification, en push si possible, sinon par SMS. Sans compte : SMS au numéro
que le professionnel a saisi, gardé chiffré au plus 25 h (décision du 2026-12-30).
"""

import logging

from django.views.decorators.debug import sensitive_variables

from apps.core.notifications import templates
from apps.core.notifications.services import notify
from apps.core.notifications.sms_quota import allow_balance_sms
from apps.core.sms import SmsDeliveryError
from apps.core.sms_service import send_sms
from apps.shops import services as shop_services
from apps.trust import services as trust_services
from apps.trust.sms_codes import sms_safe_name

from .models import Credit, Program, Reward

logger = logging.getLogger(__name__)

TEMPLATE = "loyalty_balance"


def message_context(
    shop_name: str, *, balance: int, goal: int, kind: str, reward: bool
) -> dict[str, int | str]:
    """Nom de vitrine nettoyé comme dans le SMS du code : ni lien, ni numéro, ni autre alphabet."""
    return {
        "shop": sms_safe_name(shop_name),
        "balance": balance,
        "goal": goal,
        "unit": "tampon" if kind == Program.Kind.STAMPS else "point",
        "reward": int(reward),
    }


def _live_credit(credit_id: int) -> Credit | None:
    """Crédit toujours valable : un passage annulé entre-temps n'annonce aucun solde."""
    rows = Credit.objects.select_related("card__version__program")
    return rows.filter(pk=credit_id, withdrawn_at=None).first()


def _context(credit: Credit) -> dict[str, int | str]:
    card = credit.card
    return message_context(
        shop_services.shop_summaries([card.shop_id])[card.shop_id].name,
        balance=card.balance,
        goal=card.version.goal,
        kind=card.version.program.kind,
        reward=card.rewards.filter(status=Reward.Status.UNLOCKED).exists(),
    )


def announce(credit_id: int) -> bool:
    """Prévient le client qui a un compte. Vrai s'il n'en a pas : le SMS reste à envoyer."""
    credit = _live_credit(credit_id)
    if credit is None:
        return False
    client_id = credit.card.client_id
    if client_id is None:
        return True
    trust_services.forget_visit_phone(credit.transaction_id)
    notify(client_id, TEMPLATE, _context(credit), f"{TEMPLATE}:{credit.pk}")
    return False


@sensitive_variables("phone")
def send_to_phone(credit_id: int) -> str:
    """SMS à un client sans compte. Le numéro est effacé en le lisant : jamais deux envois, au
    risque d'en perdre un si le worker s'arrête à cet instant."""
    credit = _live_credit(credit_id)
    if credit is None:
        return "cancelled"
    phone = trust_services.take_visit_phone(credit.transaction_id)
    if phone is None:
        return "no_phone"
    if not allow_balance_sms(phone):
        return "quota"
    body = templates.TEMPLATES[TEMPLATE].body(_context(credit))
    try:
        send_sms(phone, templates.sms_text(body), purpose="loyalty")
    except SmsDeliveryError as exc:
        logger.warning("loyalty_balance_sms_failed", extra={"error_type": type(exc).__name__})
        return "failed"
    return "sent"
