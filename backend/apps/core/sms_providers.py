"""Fournisseurs SMS non réels : mémoire (tests) et fichier local (développement)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar


@dataclass(frozen=True)
class SentSms:
    to: str
    message: str


class InMemorySmsSender:
    """Faux fournisseur : conserve les messages en mémoire (tests uniquement)."""

    sent: ClassVar[list[SentSms]] = []

    def send(self, to: str, message: str) -> None:
        type(self).sent.append(SentSms(to=to, message=message))

    @classmethod
    def clear(cls) -> None:
        cls.sent.clear()


class DevFileSmsSender:
    """Squelette (BE-011, phase rouge)."""

    def send(self, to: str, message: str) -> None:
        return None
