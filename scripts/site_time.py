"""The NVR's local time zone.

The recorder searches and names its archive in local wall-clock time. Set
TIME_ZONE (an IANA name such as Europe/Berlin) in .env to the zone the NVR's
clock uses; the default is UTC.
"""

from __future__ import annotations

import datetime as dt
import os
import pathlib
import shlex
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _from_env_file() -> str | None:
    try:
        lines = (ROOT / ".env").read_text().splitlines()
    except OSError:
        return None
    for raw in lines:
        line = raw.strip()
        if line.startswith("TIME_ZONE="):
            parsed = shlex.split(line.split("=", 1)[1], comments=True)
            return parsed[0] if parsed else None
    return None


def local_zone() -> dt.tzinfo:
    name = os.environ.get("TIME_ZONE") or _from_env_file() or "UTC"
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        raise SystemExit(f"Unknown TIME_ZONE {name!r}; use an IANA name such as Europe/Berlin") from None


LOCAL = local_zone()


def local_timestamp(value: str) -> float:
    """Epoch seconds for an ISO time; a time without an offset is NVR-local."""
    parsed = dt.datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=LOCAL)
    return parsed.timestamp()
