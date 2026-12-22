"""Codes OTP écrits dans un fichier dédié, pour le DÉVELOPPEMENT local uniquement.

Un code OTP est un secret d'authentification. Rien n'est écrit si `OTP_DEV_LOG_FILE` est vide
(défaut ; forcé en production) ou si `DEBUG` est faux. Le logger ne propage pas : le code
n'atteint ni la console ni les autres handlers.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from django.conf import settings

_logger = logging.getLogger("boutik224.otp_dev")


def _target() -> str:
    return str(settings.OTP_DEV_LOG_FILE) if settings.DEBUG else ""


class OtpDevFileHandler(logging.Handler):
    """Ajoute une ligne au fichier ; répertoire (0700) et fichier (0600) créés au besoin.

    Le chemin est lu à chaque écriture : aucun fichier n'est ouvert au démarrage.
    """

    def emit(self, record: logging.LogRecord) -> None:
        target = _target()
        if not target:
            return
        try:
            path = Path(target)
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as stream:
                stream.write(self.format(record) + "\n")
        except OSError:
            # Un fichier de confort ne doit jamais empêcher l'envoi du SMS.
            self.handleError(record)


def log_otp_code(phone: str, code: str) -> None:
    """Note le code envoyé au numéro E.164 `phone` ; seuls ses deux derniers chiffres restent."""
    if _target():
        _logger.info("otp_code", extra={"recipient": f"**{phone[-2:]}", "code": code})
