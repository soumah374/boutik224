"""Squelette (BE-011, phase rouge)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    count: int
    retry_after: int


def hit(key: str, *, limit: int, window_seconds: int) -> RateLimitResult:
    return RateLimitResult(allowed=True, count=0, retry_after=0)
