"""Times as the add-on writes them: UTC, to the second, with a Z ("2026-12-03T11:00:00Z")."""
from __future__ import annotations

import datetime
from typing import Optional

UTC = datetime.timezone.utc


def now_iso() -> str:
    """Now, in UTC."""
    return datetime.datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def iso_utc(t: Optional[float]) -> Optional[str]:
    """A unix time in UTC (None stays None)."""
    return None if t is None else datetime.datetime.fromtimestamp(t, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
