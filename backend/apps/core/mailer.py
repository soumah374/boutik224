"""Envoi d'e-mails (BE-014-a), derrière une interface de fournisseur comme les SMS.

`settings.EMAIL_PROVIDER` : vide (canal éteint), `smtp`, `dev_file` (développement) ou `memory`
(tests). Messages en texte brut. Aucun message d'exception ni journal ne contient l'adresse, le
sujet ou le texte : les erreurs de `smtplib` recopient le destinataire, elles ne sont donc jamais
chaînées.
"""

from __future__ import annotations

import json
import logging
import os
import smtplib
import ssl
from dataclasses import dataclass
from datetime import UTC, datetime
from email.message import EmailMessage
from email.utils import formataddr
from typing import ClassVar, Protocol

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from prometheus_client import Counter

from config.settings.prod_checks import EMAIL_SECURITY_MODES

logger = logging.getLogger(__name__)

SENDER_NAME = "Boutik224"
_FORBIDDEN_IN_ADDRESS = frozenset(' ,;<>"\r\n\t')

EMAIL_FAILED = Counter(
    "boutik_email_send_failed_total",
    "E-mails que le fournisseur n'a pas acceptés, par finalité et par type d'échec.",
    ["purpose", "kind"],
)


class EmailDeliveryError(Exception):
    """Le message n'est pas parti. Ni adresse ni contenu dans l'exception."""


class EmailTemporaryError(EmailDeliveryError):
    """Réseau, délai, refus 4xx, identifiants refusés : un nouvel essai peut réussir."""


class EmailPermanentError(EmailDeliveryError):
    """Refus définitif : adresse rejetée, message invalide, canal éteint."""


@dataclass(frozen=True)
class SentEmail:
    to: str
    subject: str
    text: str
    purpose: str


class EmailProvider(Protocol):
    def send(self, to: str, subject: str, text: str, *, purpose: str) -> None: ...


class InMemoryEmailSender:
    """Faux fournisseur : garde les messages en mémoire (tests)."""

    sent: ClassVar[list[SentEmail]] = []
    failure: ClassVar[EmailTemporaryError | EmailPermanentError | None] = None

    def send(self, to: str, subject: str, text: str, *, purpose: str) -> None:
        failure = type(self).failure
        if failure is not None:
            raise failure
        type(self).sent.append(SentEmail(to=to, subject=subject, text=text, purpose=purpose))

    @classmethod
    def clear(cls) -> None:
        cls.sent.clear()
        cls.failure = None


class DevFileEmailSender:
    """Développement : une ligne JSON par message dans un fichier local (0600), jamais d'envoi."""

    def send(self, to: str, subject: str, text: str, *, purpose: str) -> None:
        if not settings.DEBUG:
            raise ImproperlyConfigured("DevFileEmailSender est réservé au développement.")
        entry = {
            "sent_at": datetime.now(UTC).isoformat(),
            "to": to,
            "purpose": purpose,
            "subject": subject,
            "message": text,
        }
        try:
            flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT
            fd = os.open(str(settings.EMAIL_DEV_OUTBOX_FILE), flags, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as outbox:
                outbox.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            raise EmailPermanentError("Boîte d'envoi de développement inaccessible.") from None


def _message(to: str, subject: str, text: str) -> EmailMessage:
    if to.count("@") != 1 or _FORBIDDEN_IN_ADDRESS & set(to):
        raise EmailPermanentError("Destinataire invalide.")
    message = EmailMessage()
    try:
        message["From"] = formataddr((SENDER_NAME, str(settings.EMAIL_FROM)))
        message["To"] = to
        message["Subject"] = subject  # un retour à la ligne est refusé ici
        message["Auto-Submitted"] = "auto-generated"
        message.set_content(text)
    except ValueError:
        raise EmailPermanentError("En-tête invalide.") from None
    return message


def _is_temporary(error: smtplib.SMTPException) -> bool:
    if isinstance(error, smtplib.SMTPRecipientsRefused):
        return all(code < 500 for code, _ in error.recipients.values())
    if isinstance(error, smtplib.SMTPAuthenticationError):
        return True  # un mot de passe à corriger, pas un message à perdre
    if isinstance(error, smtplib.SMTPResponseException):
        return error.smtp_code < 500
    return isinstance(error, smtplib.SMTPServerDisconnected)


class SmtpEmailSender:
    def send(self, to: str, subject: str, text: str, *, purpose: str) -> None:
        security = str(settings.EMAIL_SMTP_SECURITY)
        if security not in EMAIL_SECURITY_MODES:
            raise ImproperlyConfigured("EMAIL_SMTP_SECURITY doit valoir starttls ou tls.")
        message = _message(to, subject, text)
        host, port = str(settings.EMAIL_SMTP_HOST), int(settings.EMAIL_SMTP_PORT)
        timeout = float(settings.EMAIL_SMTP_TIMEOUT)
        context = ssl.create_default_context()  # certificat et nom d'hôte vérifiés
        server: smtplib.SMTP
        try:
            if security == "tls":
                server = smtplib.SMTP_SSL(host, port, timeout=timeout, context=context)
            else:
                server = smtplib.SMTP(host, port, timeout=timeout)
            with server:
                if security == "starttls":
                    server.starttls(context=context)  # échoue plutôt que d'envoyer en clair
                server.login(str(settings.EMAIL_SMTP_USERNAME), str(settings.EMAIL_SMTP_PASSWORD))
                server.send_message(message)
        except smtplib.SMTPException as exc:
            kind = EmailTemporaryError if _is_temporary(exc) else EmailPermanentError
            raise kind(f"Envoi refusé ({type(exc).__name__}).") from None
        except OSError as exc:  # réseau, délai, certificat
            raise EmailTemporaryError(f"Serveur injoignable ({type(exc).__name__}).") from None


_PROVIDERS: dict[str, type[EmailProvider]] = {
    "smtp": SmtpEmailSender,
    "dev_file": DevFileEmailSender,
    "memory": InMemoryEmailSender,
}


def email_is_enabled() -> bool:
    return bool(str(settings.EMAIL_PROVIDER).strip())


def send_email(to: str, subject: str, text: str, *, purpose: str) -> None:
    """Envoie un message en texte brut. Lève `EmailTemporaryError` ou `EmailPermanentError`."""
    name = str(settings.EMAIL_PROVIDER).strip()
    if not name:
        raise EmailPermanentError("Canal e-mail éteint.")
    if name not in _PROVIDERS:
        raise ImproperlyConfigured(f"Fournisseur d'e-mails inconnu : {name!r}.")
    try:
        _PROVIDERS[name]().send(to, subject, text, purpose=purpose)
    except EmailDeliveryError as exc:
        kind = "temporary" if isinstance(exc, EmailTemporaryError) else "permanent"
        EMAIL_FAILED.labels(purpose=purpose, kind=kind).inc()
        logger.warning("email_failed", extra={"purpose": purpose, "error_type": kind})
        raise
