"""Faux serveur SMTP (BE-014-a) : aucune connexion n'est ouverte."""

from __future__ import annotations

from email.message import EmailMessage
from typing import Any, ClassVar


class FakeSmtp:
    instances: ClassVar[list[FakeSmtp]] = []
    failure: ClassVar[dict[str, Exception]] = {}

    def __init__(self, host: str, port: int, *, timeout: float, context: Any = None) -> None:
        self.host, self.port, self.timeout, self.context = host, port, timeout, context
        self.calls: list[str] = []
        self.credentials: tuple[str, str] | None = None
        self.messages: list[EmailMessage] = []
        type(self).instances.append(self)
        self._step("connect")

    def _step(self, name: str) -> None:
        self.calls.append(name)
        if name in type(self).failure:
            raise type(self).failure[name]

    def __enter__(self) -> FakeSmtp:
        return self

    def __exit__(self, *args: object) -> None:
        self.calls.append("quit")

    def starttls(self, *, context: Any) -> None:
        self.context = context
        self._step("starttls")

    def login(self, user: str, password: str) -> None:
        self.credentials = (user, password)
        self._step("login")

    def send_message(self, message: EmailMessage) -> None:
        self._step("send")
        self.messages.append(message)


class FakeSmtpSsl(FakeSmtp):
    instances: ClassVar[list[FakeSmtp]] = []


def reset() -> None:
    for cls in (FakeSmtp, FakeSmtpSsl):
        cls.instances.clear()
    FakeSmtp.failure = {}
