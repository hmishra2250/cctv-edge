#!/usr/bin/env python3
"""Report progress and source-time-mapped events for the archive replay arm."""

from __future__ import annotations

import collections
import datetime as dt
import json
import pathlib
import subprocess
import sys
import urllib.parse


MANIFEST = pathlib.Path("data/frigate-night-replay/manifest.json")


def main() -> int:
    if not MANIFEST.exists():
        print("No night replay manifest found", file=sys.stderr)
        return 1
    manifest = json.loads(MANIFEST.read_text())
    source_start = dt.datetime.fromisoformat(manifest["source_start"])
    wall_start = dt.datetime.fromisoformat(manifest["container_started_at"].replace("Z", "+00:00"))
    now = dt.datetime.now(dt.timezone.utc)
    elapsed = max(0, min(manifest["duration_seconds"], int((now - wall_start).total_seconds())))
    estimated_source = source_start + dt.timedelta(seconds=elapsed)
    print(f"Status: {manifest['status']}; approximately {100 * elapsed / manifest['duration_seconds']:.1f}% complete")
    print(f"Archive cursor: {estimated_source.isoformat(sep=' ', timespec='seconds')} (mapping tolerance about 15s)")

    container = subprocess.check_output(
        ["docker", "compose", "--profile", "night-replay", "ps", "-q", "frigate-night-replay"]
    ).decode().strip()
    if not container:
        print("Replay container is not running; retained results remain in data/frigate-night-replay/")
        return 0

    query = urllib.parse.urlencode({"after": wall_start.timestamp(), "limit": 5000, "include_thumbnails": 0})
    raw = subprocess.check_output([
        "docker", "compose", "--profile", "night-replay", "exec", "-T", "frigate-night-replay",
        "curl", "-fsS", f"http://127.0.0.1:5000/api/events?{query}",
    ])
    events = json.loads(raw)
    counts = collections.Counter((event.get("camera"), event.get("label")) for event in events)
    print(f"Events so far: {len(events)}")
    for (camera, label), count in sorted(counts.items()):
        print(f"  {camera}: {label} x{count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
