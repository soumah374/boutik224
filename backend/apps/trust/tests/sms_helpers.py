"""Aides des tests de la confirmation par code SMS (BE-033)."""

import re

from apps.core.sms_providers import InMemorySmsSender
from apps.trust import services

from .helpers import client_for, make_shop, shop_transactions_url

PHONE = "+224622990011"
OTHER_PHONE = "+224622990022"
_CODE = re.compile(r"(?<!\d)(\d{6})(?!\d)")


def confirm_url(shop_id: int, transaction_id: int) -> str:
    return f"{shop_transactions_url(shop_id)}{transaction_id}/confirm/"


def dispute_url(transaction_id: int) -> str:
    return f"/api/v1/transactions/{transaction_id}/dispute/"


def initiate(shop, phone: str = PHONE, user=None):
    return client_for(user or shop.owner).post(
        shop_transactions_url(shop.pk), {"phone": phone}, format="json"
    )


def confirm(shop, transaction_id: int, code: str, user=None):
    return client_for(user or shop.owner).post(
        confirm_url(shop.pk, transaction_id), {"code": code}, format="json"
    )


def last_code() -> str:
    match = _CODE.search(InMemorySmsSender.sent[-1].message)
    assert match, "aucun code à 6 chiffres dans le SMS"
    return match[1]


def wrong(code: str) -> str:
    return f"{(int(code) + 1) % 1_000_000:06d}"


def pending(shop=None, phone: str = PHONE):
    """Transaction en attente créée par le service ; renvoie (vitrine, transaction, code)."""
    shop = shop or make_shop()
    created = services.initiate_by_sms(shop.owner, shop.pk, phone)
    return shop, created, last_code()


def confirmed_by_sms(shop=None, phone: str = PHONE):
    shop, created, code = pending(shop, phone)
    return shop, services.confirm_by_code(shop.owner, shop.pk, created.pk, code)
