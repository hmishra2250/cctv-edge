#!/usr/bin/env python3
"""Persist short, original-quality NVR evidence for recovered AI events."""

from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import tempfile
import time

import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from site_time import LOCAL  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
QUEUE = ROOT / "data" / "backfill"
MEDIA = QUEUE / "media"
MAX_CLIP_SECONDS = 60


def load_environment() -> None:
    path = ROOT / ".env"
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key and key not in os.environ:
            parsed = shlex.split(value, comments=True)
            os.environ[key] = parsed[0] if parsed else ""


def preparation_module():
    path = ROOT / "scripts" / "prepare-backfill-media.py"
    spec = importlib.util.spec_from_file_location("prepare_backfill_media", path)
    if not spec or not spec.loader:
        raise RuntimeError("Could not load the archive preparation module")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def atomic_json(path: pathlib.Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(value, indent=2) + "\n")
    temporary.chmod(0o644)
    temporary.replace(path)


def cleanup_expired() -> None:
    retention_days = max(1, int(os.environ.get("EVENT_EVIDENCE_RETENTION_DAYS", "30")))
    cutoff = time.time() - retention_days * 86400
    if not MEDIA.exists():
        return
    for candidate in MEDIA.iterdir():
        if not candidate.is_dir():
            continue
        if candidate.name.startswith("."):
            # Interrupted downloads live in uniquely named hidden directories.
            # Never touch a recent directory that another exporter may own.
            if candidate.stat().st_mtime < time.time() - 6 * 3600:
                shutil.rmtree(candidate)
            continue
        try:
            metadata = json.loads((candidate / "evidence.json").read_text())
            created = dt.datetime.fromisoformat(str(metadata["createdAt"])).timestamp()
        except (OSError, ValueError, TypeError, KeyError):
            created = candidate.stat().st_mtime
        if created < cutoff:
            shutil.rmtree(candidate)


def ffmpeg(command: list[str], purpose: str) -> None:
    result = subprocess.run(command, text=True, capture_output=True, check=False)
    if result.returncode:
        raise RuntimeError(f"{purpose} failed: {result.stderr.strip()[-500:]}")


def video_codec(path: pathlib.Path) -> str:
    if not path.exists() or path.stat().st_size < 1024:
        return ""
    result = subprocess.run([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path),
    ], text=True, capture_output=True, check=False)
    return result.stdout.strip().lower() if result.returncode == 0 else ""


def encode_h264(source: pathlib.Path, destination: pathlib.Path, duration: float | None = None) -> None:
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-fflags", "+genpts+discardcorrupt",
        "-err_detect", "ignore_err", "-i", str(source),
        "-map", "0:v:0", "-map", "0:a:0?",
    ]
    if duration is not None:
        command.extend(("-t", f"{duration:.3f}"))
    # H.265 is compact for the recorder but is not a dependable browser codec
    # on Linux. Encode only these short evidence clips to high-profile H.264;
    # two threads bound thermals while CRF 18 retains forensic detail.
    command.extend((
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-threads", "2", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-avoid_negative_ts", "make_zero", "-movflags", "+faststart",
        "-f", "mp4", str(destination),
    ))
    result = subprocess.run(command, text=True, capture_output=True, check=False)
    # Some Dahua/CP Plus files end with damaged HEVC reference frames. ffmpeg
    # can report that tail error after it has already produced a complete,
    # seekable H.264 clip. Accept only a probed H.264 output, never merely a
    # non-empty partial file.
    if result.returncode and video_codec(destination) != "h264":
        raise RuntimeError(f"Browser-compatible evidence encoding failed: {result.stderr.strip()[-500:]}")


def ensure_stills(clip: pathlib.Path, snapshot: pathlib.Path, thumbnail: pathlib.Path, offset: float) -> None:
    if not snapshot.exists() or snapshot.stat().st_size < 1024:
        temporary_snapshot = snapshot.with_name(".snapshot.jpg.tmp")
        ffmpeg([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{max(.1, offset):.3f}",
            "-i", str(clip), "-frames:v", "1", "-q:v", "2", "-f", "image2", str(temporary_snapshot),
        ], "Evidence snapshot extraction")
        temporary_snapshot.replace(snapshot)
        snapshot.chmod(0o644)
    if not thumbnail.exists() or thumbnail.stat().st_size < 1024:
        temporary_thumbnail = thumbnail.with_name(".thumbnail.webp.tmp")
        ffmpeg([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(snapshot),
            "-vf", "scale='min(640,iw)':-2", "-frames:v", "1", "-quality", "88", "-f", "webp", str(temporary_thumbnail),
        ], "Evidence thumbnail extraction")
        temporary_thumbnail.replace(thumbnail)
        thumbnail.chmod(0o644)


def local_time(timestamp: float) -> dt.datetime:
    return dt.datetime.fromtimestamp(timestamp, LOCAL).replace(tzinfo=None)


def event_window(event: dict, job: dict) -> tuple[dt.datetime, dt.datetime, float]:
    start_timestamp = float(event["startTime"])
    end_timestamp = float(event.get("endTime") or start_timestamp + 10)
    clip_start = max(
        dt.datetime.fromisoformat(job["start"]),
        local_time(start_timestamp - 5),
    )
    clip_end = min(
        dt.datetime.fromisoformat(job["end"]),
        local_time(min(end_timestamp + 10, start_timestamp - 5 + MAX_CLIP_SECONDS)),
    )
    snapshot_offset = min(max(1.0, start_timestamp - clip_start.replace(tzinfo=LOCAL).timestamp() + 2), max(1.0, (clip_end - clip_start).total_seconds() / 2))
    return clip_start, clip_end, snapshot_offset


def export_event(module, job: dict, event: dict) -> dict:
    event_id = str(event["id"])
    camera = str(event["camera"])
    if not re.fullmatch(r"[a-zA-Z0-9_.-]+", event_id) or camera not in module.CAMERAS:
        raise RuntimeError("Invalid recovered event identity")
    destination = MEDIA / event_id
    clip = destination / "clip.mp4"
    snapshot = destination / "snapshot.jpg"
    thumbnail = destination / "thumbnail.webp"
    orphaned_clip = destination / ".clip.mp4.tmp"
    if video_codec(orphaned_clip) == "h264":
        orphaned_clip.replace(clip)
        clip.chmod(0o644)
    if all(path.exists() and path.stat().st_size > 1024 for path in (clip, snapshot, thumbnail)) and video_codec(clip) == "h264":
        return {"id": event_id, "status": "ready", "bytes": clip.stat().st_size, "reused": True}

    start, end, snapshot_offset = event_window(event, job)
    if video_codec(clip) == "h264":
        ensure_stills(clip, snapshot, thumbnail, snapshot_offset)
        return {"id": event_id, "status": "ready", "bytes": clip.stat().st_size, "reused": True}

    # Upgrade evidence created by older builds without redownloading the NVR
    # source. The source clip is already the original 1080p/25 FPS stream; only
    # its browser-incompatible HEVC codec needs replacement.
    if clip.exists() and clip.stat().st_size > 1024 and video_codec(clip):
        converted = destination / ".clip-h264.mp4.tmp"
        encode_h264(clip, converted)
        converted.replace(clip)
        clip.chmod(0o644)
        metadata_path = destination / "evidence.json"
        try:
            metadata = json.loads(metadata_path.read_text())
        except (OSError, ValueError, TypeError):
            metadata = {"id": event_id, "camera": camera, "createdAt": dt.datetime.now(dt.timezone.utc).isoformat()}
        metadata.update(quality="original NVR main stream", codec="H.264 High", playbackRate=1)
        atomic_json(metadata_path, metadata)
        ensure_stills(clip, snapshot, thumbnail, snapshot_offset)
        return {"id": event_id, "status": "ready", "bytes": clip.stat().st_size, "reused": False, "converted": True}

    if end <= start:
        raise RuntimeError("Recovered event has an empty evidence interval")
    channel = int(module.CAMERAS[camera][0])
    items = module.recordings(os.environ["NVR_HOST"], channel, start, end)
    event_items = [
        item for item in items
        if item.get("Flags[0]") == "Event" or "[M]" in item.get("FilePath", "")
    ]
    # Prefer the recorder's short motion files. A continuously retained [R]
    # file can span 20 minutes; downloading that whole file for a 15-second
    # event would defeat evidence-only storage. Fall back to continuous media
    # only when the NVR did not create an event file for the interval.
    if event_items:
        items = event_items
    elif event.get("_background") and any(
        (module.parse_time(item["EndTime"]) - module.parse_time(item["StartTime"])).total_seconds() > 300
        for item in items
    ):
        raise RuntimeError("Deferred large continuous NVR file until this event is opened")
    planned = []
    covered_until = start
    for item in items:
        item_start = module.parse_time(item["StartTime"])
        piece_start = max(start, item_start, covered_until)
        piece_end = min(end, module.parse_time(item["EndTime"]))
        if piece_end > piece_start:
            planned.append((item, item_start, piece_start, piece_end))
            covered_until = piece_end
    if not planned:
        raise RuntimeError("The NVR no longer retains this event interval")

    MEDIA.mkdir(parents=True, exist_ok=True)
    destination.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f".{event_id}-", dir=MEDIA) as temporary_name:
        temporary = pathlib.Path(temporary_name)
        directives = ["ffconcat version 1.0\n"]
        selected = 0
        clip_seconds = 0.0
        for index, (item, item_start, piece_start, piece_end) in enumerate(planned):
            raw = temporary / f"{index:03d}.dav"
            seekable = temporary / f"{index:03d}.mkv"
            module.curl(f"http://{os.environ['NVR_HOST']}/cgi-bin/RPC_Loadfile{item['FilePath']}", raw)
            if raw.stat().st_size < 1024:
                continue
            result = subprocess.run([
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-fflags", "+genpts+discardcorrupt",
                "-i", str(raw), "-map", "0:v:0", "-map", "0:a:0?", "-c:v", "copy", "-c:a", "aac",
                "-avoid_negative_ts", "make_zero", str(seekable),
            ], text=True, capture_output=True, check=False)
            if result.returncode or not seekable.exists() or seekable.stat().st_size < 1024:
                continue
            inpoint = (piece_start - item_start).total_seconds()
            outpoint = (piece_end - item_start).total_seconds()
            duration = (piece_end - piece_start).total_seconds()
            directives.extend((
                f"file '{seekable}'\n", f"inpoint {inpoint:.3f}\n", f"outpoint {outpoint:.3f}\n", f"duration {duration:.3f}\n",
            ))
            selected += 1
            clip_seconds += duration
        if not selected:
            raise RuntimeError("Every NVR file for this event was unreadable")

        concat = temporary / "files.ffconcat"
        concat.write_text("".join(directives))
        temporary_clip = destination / ".clip.mp4.tmp"
        assembled = temporary / "assembled.mkv"
        ffmpeg([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(concat),
            "-map", "0:v:0", "-map", "0:a:0?", "-t", f"{clip_seconds:.3f}", "-c", "copy",
            "-avoid_negative_ts", "make_zero", str(assembled),
        ], "Evidence clip assembly")
        encode_h264(assembled, temporary_clip, clip_seconds)
        if temporary_clip.stat().st_size < 1024:
            raise RuntimeError("The assembled evidence clip was empty")
        temporary_clip.replace(clip)
        clip.chmod(0o644)

        ensure_stills(clip, snapshot, thumbnail, min(snapshot_offset, max(.1, clip_seconds - .1)))

    metadata = {
        "id": event_id, "camera": camera, "sourceStart": start.isoformat(), "sourceEnd": end.isoformat(),
        "durationSeconds": clip_seconds, "snapshotOffsetSeconds": snapshot_offset, "createdAt": dt.datetime.now(dt.timezone.utc).isoformat(),
        "quality": "original NVR main stream", "codec": "H.264 High", "playbackRate": 1,
    }
    atomic_json(destination / "evidence.json", metadata)
    return {"id": event_id, "status": "ready", "bytes": clip.stat().st_size, "reused": False}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("job_id")
    parser.add_argument("--limit", type=int, default=0)
    arguments = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9-]+", arguments.job_id):
        raise SystemExit("Invalid job id")
    load_environment()
    cleanup_expired()
    module = preparation_module()
    job = json.loads((QUEUE / f"{arguments.job_id}.json").read_text())
    events = json.loads((QUEUE / f"{arguments.job_id}.events.json").read_text())
    candidates = [event for event in events if event.get("endTime") and event.get("camera") in module.CAMERAS]
    if arguments.limit > 0:
        candidates = candidates[:arguments.limit]
    progress_path = QUEUE / f"{arguments.job_id}.evidence.json"
    results = []
    for index, event in enumerate(candidates):
        atomic_json(progress_path, {
            "status": "running", "completed": index, "total": len(candidates), "currentEvent": event["id"],
            "updatedAt": dt.datetime.now(dt.timezone.utc).isoformat(), "results": results,
        })
        try:
            results.append(export_event(module, job, event))
        except Exception as error:
            results.append({"id": event.get("id"), "status": "failed", "error": str(error)[:500]})
    atomic_json(progress_path, {
        "status": "completed", "completed": len(candidates), "total": len(candidates), "currentEvent": None,
        "updatedAt": dt.datetime.now(dt.timezone.utc).isoformat(), "results": results,
    })
    print(json.dumps({
        "events": len(candidates), "ready": sum(item["status"] == "ready" for item in results),
        "failed": sum(item["status"] == "failed" for item in results),
    }))
    return 1 if any(item["status"] == "failed" for item in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
