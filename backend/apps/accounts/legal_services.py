"""Enregistrement des accords sur les textes (BE-075). Ajout seulement, rejouable sans doublon.

Le compte est verrouillé avant toute écriture : deux demandes simultanées ne s'ajoutent pas, et
une suppression ou une suspension en cours passe avant. N'importe pas `services` (cycle avec
`shops`).
"""

from __future__ import annotations

import logging

import redis
from django.conf import settings
from django.db import transaction

from apps.core.exceptions import RateLimitedError
from apps.core.rate_limit import hit

from . import metrics, selectors
from .errors import (
    AccountDisabledError,
    LegalDocumentMissingError,
    LegalNotPublishedError,
    LegalVersionOutdatedError,
)
from .models import LegalAcceptance, User

logger = logging.getLogger(__name__)

Document = LegalAcceptance.Document


def enforce_acceptance_quota(user_id: int) -> None:
    """Demandes d'accord par personne : rejeux et demandes refusées compris, donc à appeler avant
    de lire le corps. Ouvert si Redis est indisponible."""
    try:
        result = hit(
            f"legal:accept:quota:user:{user_id}",
            limit=int(settings.LEGAL_ACCEPTANCE_LIMIT),
            window_seconds=int(settings.LEGAL_ACCEPTANCE_WINDOW_SECONDS),
        )
    except redis.RedisError:
        logger.error("legal_acceptance_quota_unavailable")
        return
    if not result.allowed:
        metrics.QUOTA_REACHED.labels(scope="legal_accept").inc()
        raise RateLimitedError(retry_after=result.retry_after)


def _require_current(sent: dict[str, str], current: dict[str, str]) -> None:
    """Seule la version en ligne s'accepte. Les clés sont les noms des champs de la demande."""
    if not all(current.values()):
        raise LegalNotPublishedError()
    if sent != current:
        raise LegalVersionOutdatedError(current)


def _record(user: User, document: str, version: str, context: str | None = None) -> None:
    """Sous le verrou du compte. `context` absent : premier accord sur ce document, ou suivant."""
    earlier = set(
        LegalAcceptance.objects.filter(user=user, document=document).values_list(
            "version", flat=True
        )
    )
    if version in earlier:
        return
    if context is None:
        context = LegalAcceptance.Context.NEW_VERSION if earlier else LegalAcceptance.Context.SIGNUP
    LegalAcceptance.objects.create(user=user, document=document, version=version, context=context)


def accept_documents(
    user: User, *, terms_version: str | None = None, privacy_version: str | None = None
) -> None:
    """Enregistre l'accord aux documents EN ATTENTE, ensemble ou pas du tout. Rien n'est écrit pour
    un document déjà couvert, même cité et même si sa version courante est plus récente : la
    personne n'a pas été invitée à la lire."""
    if not settings.LEGAL_TERMS_VERSION:
        raise LegalNotPublishedError()
    sent = {Document.TERMS: terms_version, Document.PRIVACY: privacy_version}
    with transaction.atomic():
        account = User.objects.select_for_update(no_key=True).get(pk=user.pk)
        if account.is_anonymized or not account.is_active:
            raise AccountDisabledError()
        # Relu sous le verrou : un rejeu simultané n'a plus rien en attente.
        pending = selectors.pending_documents(account)
        _require_pending(sent, pending)
        for document, version in pending:
            _record(account, document, version)


def _require_pending(sent: dict[Document, str | None], pending: list[tuple[str, str]]) -> None:
    """Chaque document en attente est cité, dans sa version en ligne."""
    current = {f"{document}_version": version for document, version in pending}
    given = {f"{document}_version": sent[Document(document)] for document, _ in pending}
    if missing := {field: current[field] for field, version in given.items() if version is None}:
        raise LegalDocumentMissingError(missing)
    if given != current:
        raise LegalVersionOutdatedError(current)


def check_public_profile_version(version: str) -> None:
    """Refuse une version qui n'est pas en ligne, avant que l'appelant ne compte quoi que ce
    soit."""
    field = "public_profile_consent_version"
    _require_current({field: version}, {field: settings.LEGAL_PUBLIC_PROFILE_VERSION})


def record_public_profile_consent(user: User, version: str) -> None:
    """Accord pour que les informations de la vitrine soient publiques, donné à sa création.
    `user` : déjà verrouillé et admis par l'appelant, dans sa transaction."""
    check_public_profile_version(version)
    _record(user, Document.PUBLIC_PROFILE, version, LegalAcceptance.Context.SHOP_CREATION)
