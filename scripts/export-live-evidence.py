#!/usr/bin/env python3
"""Export a bounded batch of recent live Frigate events as playable HD evidence."""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import pathlib
import sqlite3
import subprocess
import tempfile

import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from site_time import LOCAL  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
QUEUE = ROOT / "data" / "backfill"
DATABASE = ROOT / "data" / "frigate" / "frigate.db"
REQUESTS = QUEUE / "evidence-requests"
SKIPPED = QUEUE / "live.evidence-skipped.json"


def load_exporter():
    path = ROOT / "scripts" / "export-backfill-evidence.py"
    spec = importlib.util.spec_from_file_location("export_backfill_evidence", path)
    if not spec or not spec.loader:
        raise RuntimeError("Could not load the evidence exporter")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def requested_ids() -> list[str]:
    if not REQUESTS.exists():
        return []
    return [path.stem for path in sorted(REQUESTS.glob("*.json"), key=lambda item: item.stat().st_mtime) if path.stem]


def clear_request(event_id: str) -> None:
    try:
        (REQUESTS / f"{event_id}.json").unlink(missing_ok=True)
    except OSError:
        # Evidence is already playable. A stale prioritization hint must not
        # fail the exporter; the installer and API repair directory mode.
        pass


def skipped_events() -> dict[str, dict]:
    try:
        value = json.loads(SKIPPED.read_text())
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def recent_events(days: int) -> list[dict]:
    cutoff = dt.datetime.now(dt.timezone.utc).timestamp() - days * 86400
    connection = sqlite3.connect(f"file:{DATABASE}?mode=ro", uri=True, timeout=5)
    try:
        rows = connection.execute(
            """
            SELECT id, camera, label, start_time, end_time, COALESCE(top_score, score)
            FROM event
            WHERE end_time IS NOT NULL
              AND (false_positive = 0 OR false_positive IS NULL)
              AND start_time >= ?
            ORDER BY start_time DESC
            """,
            (cutoff,),
        ).fetchall()
    finally:
        connection.close()
    return [
        {"id": row[0], "camera": row[1], "label": row[2], "startTime": row[3], "endTime": row[4], "score": row[5]}
        for row in rows
    ]


def recovered_events(days: int) -> list[dict]:
    cutoff = dt.datetime.now(dt.timezone.utc).timestamp() - days * 86400
    events = []
    for path in QUEUE.glob("*.events.json"):
        try:
            value = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        if not isinstance(value, list):
            continue
        events.extend(
            event for event in value
            if isinstance(event, dict) and event.get("id") and event.get("endTime") and float(event.get("startTime", 0)) >= cutoff
        )
    return events


def job_for(event: dict) -> dict:
    start = dt.datetime.fromtimestamp(float(event["startTime"]) - 15, LOCAL).replace(tzinfo=None)
    end = dt.datetime.fromtimestamp(float(event["endTime"]) + 20, LOCAL).replace(tzinfo=None)
    return {"start": start.isoformat(), "end": end.isoformat()}


def export_frigate_event(exporter, event: dict) -> dict:
    """Prefer Frigate's already-bounded 1080p clip for live events."""
    event_id = str(event["id"])
    destination = exporter.MEDIA / event_id
    clip = destination / "clip.mp4"
    snapshot = destination / "snapshot.jpg"
    thumbnail = destination / "thumbnail.webp"
    if exporter.video_codec(clip) == "h264" and snapshot.exists() and thumbnail.exists():
        return {"id": event_id, "status": "ready", "bytes": clip.stat().st_size, "reused": True}

    destination.mkdir(parents=True, exist_ok=True)
    exporter.MEDIA.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f".{event_id}-frigate-", dir=exporter.MEDIA) as temporary_name:
        source = pathlib.Path(temporary_name) / "source.mp4"
        with source.open("wb") as output:
            result = subprocess.run([
                "docker", "compose", "exec", "-T", "frigate", "curl", "-fsS",
                f"http://127.0.0.1:5000/api/events/{event_id}/clip.mp4",
            ], cwd=ROOT, stdout=output, stderr=subprocess.PIPE, check=False)
        if result.returncode or not source.exists() or source.stat().st_size < 1024:
            detail = result.stderr.decode(errors="replace").strip()[-300:]
            raise RuntimeError(f"Frigate source clip unavailable: {detail}")
        temporary_clip = destination / ".clip.mp4.tmp"
        exporter.encode_h264(source, temporary_clip)
        temporary_clip.replace(clip)
        clip.chmod(0o644)

    duration = max(1.0, float(event.get("endTime") or event["startTime"] + 10) - float(event["startTime"]))
    exporter.ensure_stills(clip, snapshot, thumbnail, min(3.0, duration / 2))
    exporter.atomic_json(destination / "evidence.json", {
        "id": event_id,
        "camera": event["camera"],
        "sourceStart": dt.datetime.fromtimestamp(float(event["startTime"]), LOCAL).isoformat(),
        "sourceEnd": dt.datetime.fromtimestamp(float(event.get("endTime") or event["startTime"]), LOCAL).isoformat(),
        "durationSeconds": duration,
        "createdAt": dt.datetime.now(dt.timezone.utc).isoformat(),
        "quality": "Frigate event from original NVR main stream",
        "codec": "H.264 High",
        "playbackRate": 1,
    })
    return {"id": event_id, "status": "ready", "bytes": clip.stat().st_size, "reused": False}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=4, help="Maximum new clips to encode in this run")
    parser.add_argument("--days", type=int, default=30)
    arguments = parser.parse_args()
    exporter = load_exporter()
    exporter.load_environment()
    exporter.cleanup_expired()
    archive = exporter.preparation_module()
    requested = requested_ids()
    requested_order = {event_id: index for index, event_id in enumerate(requested)}
    skipped = skipped_events()
    skipped_cutoff = dt.datetime.now(dt.timezone.utc).timestamp() - 86400
    live = recent_events(max(1, arguments.days))
    live_ids = {event["id"] for event in live}
    unique = {event["id"]: event for event in [*live, *recovered_events(max(1, arguments.days))]}
    events = list(unique.values())
    events.sort(key=lambda event: (0, requested_order[event["id"]]) if event["id"] in requested_order else (1, -float(event["startTime"])))
    candidates = []
    for event in events:
        media = exporter.MEDIA / event["id"]
        clip = media / "clip.mp4"
        # Every committed evidence clip is written by encode_h264 and promoted
        # atomically. Avoid launching ffprobe for the entire multi-day index on
        # every two-minute poll; startup otherwise grows linearly with history.
        if clip.exists() and clip.stat().st_size > 1024 and (media / "snapshot.jpg").exists():
            clear_request(event["id"])
            continue
        if event["id"] not in live_ids and event["id"] not in requested_order and float(skipped.get(event["id"], {}).get("timestamp", 0)) >= skipped_cutoff:
            continue
        event = {**event, "_background": event["id"] not in requested_order}
        candidates.append(event)
        if len(candidates) >= max(1, arguments.limit):
            break

    results = []
    progress = QUEUE / "live.evidence.json"
    for index, event in enumerate(candidates):
        exporter.atomic_json(progress, {
            "status": "running", "completed": index, "total": len(candidates), "currentEvent": event["id"],
            "updatedAt": dt.datetime.now(dt.timezone.utc).isoformat(), "results": results,
        })
        try:
            if event["id"] in live_ids:
                try:
                    result = export_frigate_event(exporter, event)
                except Exception:
                    result = exporter.export_event(archive, job_for(event), event)
            else:
                result = exporter.export_event(archive, job_for(event), event)
            results.append(result)
            skipped.pop(event["id"], None)
        except Exception as error:
            results.append({"id": event["id"], "status": "failed", "error": str(error)[:500]})
            skipped[event["id"]] = {"timestamp": dt.datetime.now(dt.timezone.utc).timestamp(), "error": str(error)[:500]}
        clear_request(event["id"])
        exporter.atomic_json(SKIPPED, skipped)
    exporter.atomic_json(progress, {
        "status": "completed", "completed": len(candidates), "total": len(candidates), "currentEvent": None,
        "updatedAt": dt.datetime.now(dt.timezone.utc).isoformat(), "results": results,
    })
    print(json.dumps({
        "events": len(candidates), "ready": sum(item["status"] == "ready" for item in results),
        "failed": sum(item["status"] == "failed" for item in results),
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
