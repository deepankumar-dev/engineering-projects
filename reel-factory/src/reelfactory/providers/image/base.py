"""Image provider interface and its errors.

A provider turns a prompt into picture BYTES (whatever format it returns); the images stage validates and
re-encodes them. Providers never write files and never fall back to another provider: that decision (and
the rule that one video uses one provider) belongs to the stage.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Protocol


class ImageError(Exception):
    """The provider could not produce a picture (auth, outage, rejected prompt, bad reply)."""


class QuotaExhausted(ImageError):
    """The DAILY free quota is used up. Waiting seconds cannot fix it, so there is no backoff: the stage
    fails at once and records `retry_after`. It is not the code's fault, so it does not use up an attempt."""

    free_retry = True  # read by runner.mark_failed

    def __init__(self, provider: str, retry_after: datetime, detail: str = "") -> None:
        text = f"{provider}: daily image quota used up; retry after {retry_after:%Y-%m-%d %H:%M} UTC"
        super().__init__(f"{text} ({detail})" if detail else text)
        self.retry_after = retry_after


class ImageProvider(Protocol):
    name: str  # recorded in provenance and used to pin a job to one provider

    def generate(self, prompt: str, *, variant: int) -> bytes: ...


def next_utc_midnight(now: datetime) -> datetime:
    """The next 00:00 UTC strictly after `now` (when the free quota resets)."""
    utc = now.astimezone(UTC)
    return utc.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
