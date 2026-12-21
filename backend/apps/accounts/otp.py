"""Squelette (BE-011, phase rouge)."""

from __future__ import annotations

import secrets  # noqa: F401


def check_configuration() -> None:
    return None


def generate_code() -> str:
    return "000000"


def code_key(phone_hash: str) -> str:
    return ""


def code_hash(phone_hash: str, code: str) -> str:
    return ""


def store_code(phone_hash: str, code: str) -> None:
    return None
