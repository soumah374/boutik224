"""Logique métier des transactions (BE-032)."""

import logging
import re
from datetime import date
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import redis
from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.core.exceptions import RateLimitedError
from apps.core.outbox import publish_event
from apps.core.rate_limit import hit
from apps.shops import services as shop_services

from .errors import AccountUnavailableError, DailyTransactionExistsError, OwnShopError
from .models import Transaction

logger = logging.getLogger(__name__)

CONAKRY = ZoneInfo("Africa/Conakry")
EVENT_VERSION = 1
_QR_PATH = re.compile(r"/q/([^/]+)/?\Z")


def read_qr_token(scanned: str) -> str:
    """Jeton seul, ou dernier segment d'une URL scannée `…/q/<jeton>/` ; vide si illisible.

    L'URL n'est jamais suivie et son hôte est ignoré : seule la signature du jeton fait foi.
    """
    if "/" not in scanned:
        return scanned
    try:
        path = urlsplit(scanned).path
    except ValueError:
        return ""
    found = _QR_PATH.search(path)
    return found[1] if found else ""


def conakry_day() -> date:
    return timezone.localdate(timezone=CONAKRY)


def confirm_by_qr(client: User, scanned: str) -> Transaction:
    """Confirme la prestation du jour à partir du QR scanné par le client.

    Jeton refusé : `invalid_qr_token` (levée par `shops`).
    """
    _enforce_creation_quota(client)
    shop = shop_services.verify_qr_token(read_qr_token(scanned))
    if shop.owner_id == client.pk:
        raise OwnShopError()
    with transaction.atomic():
        _lock_live_account(client)
        created = _insert_pending(client, shop.pk, Transaction.Method.QR)
        created.transition_to(Transaction.Status.CONFIRMED)
        _publish("transaction.confirmed", created)
    return created


def _enforce_creation_quota(client: User) -> None:
    """Quota par compte, refus compris. Ouvert si Redis tombe : la contrainte en base reste."""
    try:
        result = hit(
            f"trust:create:quota:user:{client.pk}",
            limit=int(settings.TRANSACTION_CREATE_LIMIT),
            window_seconds=int(settings.TRANSACTION_CREATE_WINDOW_SECONDS),
        )
    except redis.RedisError:
        logger.error("transaction_quota_unavailable")
        return
    if not result.allowed:
        raise RateLimitedError(retry_after=result.retry_after)


def _lock_live_account(client: User) -> None:
    """Attend une suppression de compte en cours : aucune prestation après elle."""
    live = User.objects.select_for_update().filter(
        pk=client.pk, is_active=True, anonymized_at__isnull=True
    )
    if live.first() is None:
        raise AccountUnavailableError()


def _insert_pending(client: User, shop_id: int, method: str) -> Transaction:
    """La contrainte unique en base arbitre les doublons, y compris concurrents."""
    day = conakry_day()
    try:
        with transaction.atomic():
            return Transaction.objects.create(
                client=client, shop_id=shop_id, method=method, day=day
            )
    except IntegrityError:
        if Transaction.objects.filter(client=client, shop_id=shop_id, day=day).exists():
            raise DailyTransactionExistsError() from None
        raise


def _publish(event_type: str, subject: Transaction) -> None:
    publish_event(
        event_type,
        {
            "version": EVENT_VERSION,
            "transaction_id": subject.pk,
            "shop_id": subject.shop_id,
            "client_id": subject.client_id,
        },
    )
