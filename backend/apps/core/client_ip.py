"""Squelette (BE-011, phase rouge)."""

from __future__ import annotations

from django.http import HttpRequest


def get_client_ip(request: HttpRequest) -> str:
    return ""


def ip_bucket(ip: str) -> str:
    return ""
