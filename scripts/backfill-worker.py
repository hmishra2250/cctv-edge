#!/usr/bin/env python3
"""Execute persistent UI backfill jobs without exposing Docker to the web app."""

from __future__ import annotations

import datetime as dt
import fcntl
import json
import os
import pathlib
import re
import signal
import subprocess
import sys
import time
import urllib.parse

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from site_time import local_timestamp  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
QUEUE = ROOT / "data" / "backfill"
LOCK = QUEUE / "worker.lock"
POLL_SECONDS = 5
stopping = False


def save(path: pathlib.Path, job: dict) -> None:
    job["updatedAt"] = dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(job, indent=2) + "\n")
    temporary.chmod(0o644)
    temporary.replace(path)


def read_job(path: pathlib.Path) -> dict:
    try:
        value = json.loads(path.read_text())
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def cancellation_requested(path: pathlib.Path) -> bool:
    current = read_job(path)
    return bool(current.get("cancelRequestedAt")) or current.get("phase") == "cancelling"


def terminate_process(process: subprocess.Popen[str]) -> None:
    if process.poll() is not None:
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
        process.wait(timeout=8)
    except (ProcessLookupError, subprocess.TimeoutExpired):
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def pending_jobs() -> list[tuple[pathlib.Path, dict]]:
    jobs = []
    for path in QUEUE.glob("*.json"):
        if not re.fullmatch(r"[a-z0-9-]+\.json", path.name, re.IGNORECASE):
            continue
        try:
            job = json.loads(path.read_text())
            if not isinstance(job, dict):
                continue
            retry_at = job.get("nextAttemptAt")
            retry_ready = not retry_at or dt.datetime.fromisoformat(retry_at.replace("Z", "+00:00")).timestamp() <= time.time()
            if job.get("status") == "pending" and retry_ready:
                jobs.append((path, job))
        except (OSError, ValueError):
            continue
    return sorted(jobs, key=lambda item: item[1].get("createdAt", ""))


def defer_pending_jobs(until: dt.datetime) -> None:
    retry_at = until.isoformat().replace("+00:00", "Z")
    for other_path in QUEUE.glob("*.json"):
        if other_path.name.endswith(".events.json"):
            continue
        try:
            other = json.loads(other_path.read_text())
            if isinstance(other, dict) and other.get("status") == "pending":
                other["nextAttemptAt"] = retry_at
                save(other_path, other)
        except (OSError, ValueError):
            continue


def archive_stamp(value: str) -> str:
    parsed = dt.datetime.fromisoformat(value)
    return parsed.strftime("%Y_%m_%d_%H_%M_%S")


def replay_events(started_at: float) -> list[dict]:
    container = subprocess.run(
        ["docker", "compose", "--profile", "night-replay", "ps", "-q", "frigate-night-replay"],
        cwd=ROOT, text=True, capture_output=True, check=False,
    ).stdout.strip()
    if not container:
        return []
    query = urllib.parse.urlencode({"after": started_at, "limit": 5000, "include_thumbnails": 0})
    result = subprocess.run(
        ["docker", "exec", container, "curl", "-fsS", f"http://127.0.0.1:5000/api/events?{query}"],
        text=True, capture_output=True, check=False,
    )
    if result.returncode:
        return []
    try:
        payload = json.loads(result.stdout)
        return payload if isinstance(payload, list) else []
    except ValueError:
        return []


def prepared_timelines() -> tuple[float, dict[str, list[dict]]]:
    try:
        prepared = json.loads((ROOT / "data" / "frigate-night-replay" / "input" / "prepared.json").read_text())
        duration = float(prepared.get("replayDuration", 0))
        timelines = {
            item["camera"]: item.get("timeline", [])
            for item in prepared.get("files", [])
            if isinstance(item, dict) and isinstance(item.get("camera"), str)
        }
        return duration, timelines
    except (OSError, ValueError, TypeError):
        return 0, {}


def persist_coverage_manifest(job: dict) -> None:
    """Retain the exact source intervals assembled for this job.

    prepared.json is reused by the next replay, so copying it into the queue
    is what makes historical processing coverage durable and auditable.
    """
    source = ROOT / "data" / "frigate-night-replay" / "input" / "prepared.json"
    prepared = json.loads(source.read_text())
    prepared["jobId"] = job["id"]
    target = QUEUE / f"{job['id']}.coverage.json"
    temporary = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(prepared, indent=2) + "\n")
    temporary.chmod(0o644)
    temporary.replace(target)


def source_time(camera: str, offset: float, timelines: dict[str, list[dict]]) -> float | None:
    for segment in timelines.get(camera, []):
        replay_start = float(segment["replayStart"])
        replay_end = float(segment["replayEnd"])
        if replay_start <= offset <= replay_end + 0.5:
            start = local_timestamp(str(segment["sourceStart"]))
            return start + max(0, min(offset - replay_start, replay_end - replay_start))
    return None


def store_events(job: dict, wall_started_at: float, timelines: dict[str, list[dict]]) -> int:
    source_start = local_timestamp(job["start"])
    source_end = local_timestamp(job["end"])
    mapped = []
    for event in replay_events(wall_started_at):
        if not event.get("id") or not event.get("camera") or not event.get("label") or not isinstance(event.get("start_time"), (int, float)):
            continue
        camera = str(event["camera"]).removesuffix("_replay")
        replay_offset = max(0, event["start_time"] - wall_started_at)
        start_time = source_time(camera, replay_offset, timelines)
        if start_time is None and timelines.get(camera):
            # A shorter sparse camera is padded with black frames so it does
            # not restart while another selected camera is still replaying.
            continue
        if start_time is None:
            start_time = source_start + replay_offset
        if start_time > source_end:
            continue
        end = event.get("end_time")
        if isinstance(end, (int, float)):
            end_offset = max(0, end - wall_started_at)
            end_time = source_time(camera, end_offset, timelines)
            if end_time is None and timelines.get(camera):
                end_time = local_timestamp(str(timelines[camera][-1]["sourceEnd"]))
            elif end_time is None:
                end_time = source_start + end_offset
        else:
            end_time = None
        score = event.get("top_score", event.get("score"))
        data = event.get("data") if isinstance(event.get("data"), dict) else {}
        if not isinstance(score, (int, float)):
            score = data.get("score") if isinstance(data.get("score"), (int, float)) else None
        mapped.append({
            "id": f"backfill_{job['id']}_{event['id']}",
            "camera": camera,
            "label": event["label"],
            "startTime": start_time,
            "endTime": end_time,
            "score": score,
            "subLabel": event.get("sub_label"),
            "hasClip": False,
            "hasSnapshot": False,
            "zones": event.get("zones") if isinstance(event.get("zones"), list) else [],
            "description": "Recovered from NVR archive backfill",
        })
    target = QUEUE / f"{job['id']}.events.json"
    temporary = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(mapped, indent=2) + "\n")
    temporary.chmod(0o644)
    temporary.replace(target)
    return len(mapped)


def replay_error() -> str | None:
    result = subprocess.run(
        ["docker", "compose", "--profile", "night-replay", "logs", "--tail", "160", "frigate-night-replay"],
        cwd=ROOT, text=True, capture_output=True, check=False,
    )
    logs = result.stdout + result.stderr
    if "401 Unauthorized" in logs:
        return "The NVR rejected the archive login (401). The account may be temporarily throttled; the job can be queued again after the NVR session clears."
    if "Unable to read frames" in logs and "No route to host" in logs:
        return "The NVR was unreachable while the archive replay started."
    return None


def stop_replay() -> None:
    subprocess.run(
        ["docker", "compose", "--profile", "night-replay", "stop", "frigate-night-replay"],
        cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
    )


def run(path: pathlib.Path, job: dict) -> None:
    start = dt.datetime.fromisoformat(job["start"])
    end = dt.datetime.fromisoformat(job["end"])
    duration = int((end - start).total_seconds())
    attempt_started_at = job.get("attemptStartedAt") or dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")
    job.update(status="running", phase="preparing", progress=0, events=0, attemptStartedAt=attempt_started_at)
    job.pop("error", None)
    job.pop("nextAttemptAt", None)
    save(path, job)
    # Archive discovery/download can take materially longer than container
    # startup. Do not count that preparation time as replay progress.
    started_at = time.time()

    command = [
        str(ROOT / "scripts" / "start-night-replay.sh"), archive_stamp(job["start"]), archive_stamp(job["end"]),
        ",".join(job["cameras"]), "motion" if job.get("archiveMode") == "motion" or job.get("mode") == "suggested" else "all",
    ]
    environment = os.environ.copy()
    environment.update({
        "BACKFILL_JOB_ID": str(job["id"]),
        "BACKFILL_PROGRESS_FILE": str(QUEUE / f"{job['id']}.progress.json"),
        "BACKFILL_RESUME_AFTER": str(dt.datetime.fromisoformat(attempt_started_at.replace("Z", "+00:00")).timestamp()),
    })
    stdout_path = QUEUE / f".{job['id']}.worker.stdout.log"
    stderr_path = QUEUE / f".{job['id']}.worker.stderr.log"
    stdout_handle = stdout_path.open("w")
    stderr_handle = stderr_path.open("w")
    process = subprocess.Popen(
        command, cwd=ROOT, env=environment, text=True, stdout=stdout_handle, stderr=stderr_handle,
        start_new_session=True,
    )
    # The preparation summary can exceed an OS pipe buffer. Let the child
    # write to bounded per-job files so the worker never deadlocks while it is
    # polling for cancellation.
    stdout_handle.close()
    stderr_handle.close()
    while process.poll() is None:
        if stopping or cancellation_requested(path):
            terminate_process(process)
            stop_replay()
            if stopping:
                job.update(status="pending", phase="waiting", progress=0, error="Worker restarted; prepared cameras were kept and the job will resume automatically.")
            else:
                job.update(status="cancelled", phase="cancelled", error="Cancelled by user. Prepared cameras were kept so this job can resume.")
            save(path, job)
            stdout_path.unlink(missing_ok=True)
            stderr_path.unlink(missing_ok=True)
            return
        time.sleep(1)
    process.wait()
    try:
        stdout = stdout_path.read_text()
    except OSError:
        stdout = ""
    try:
        stderr = stderr_path.read_text()
    except OSError:
        stderr = ""
    stdout_path.unlink(missing_ok=True)
    stderr_path.unlink(missing_ok=True)
    if stopping or cancellation_requested(path):
        stop_replay()
        if stopping:
            job.update(status="pending", phase="waiting", progress=0, error="Worker restarted; prepared cameras were kept and the job will resume automatically.")
        else:
            job.update(status="cancelled", phase="cancelled", error="Cancelled by user. Prepared cameras were kept so this job can resume.")
        save(path, job)
        stdout_path.unlink(missing_ok=True)
        stderr_path.unlink(missing_ok=True)
        return
    if process.returncode:
        raw_detail = (stderr or stdout or "Replay service failed to start").strip()
        last_line = next((line.strip() for line in reversed(raw_detail.splitlines()) if line.strip()), "Replay service failed to start")
        detail = last_line.removeprefix("RuntimeError: ")[-700:]
        if "authentication preflight failed (401)" in raw_detail:
            retry = dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=15)
            job.update(
                status="pending", phase="waiting", progress=0,
                error="The NVR rejected the configured archive credentials (401). Waiting 15 minutes before retry; set NVR_USERNAME/NVR_PASSWORD if the recorder account differs from the cameras.",
                nextAttemptAt=retry.isoformat().replace("+00:00", "Z"),
            )
            defer_pending_jobs(retry)
        else:
            job.update(status="failed", phase="failed", error=detail)
        save(path, job)
        return

    job["phase"] = "detecting"
    save(path, job)

    try:
        persist_coverage_manifest(job)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Could not retain coverage manifest for {job['id']}: {error}", file=sys.stderr, flush=True)

    try:
        manifest = json.loads((ROOT / "data" / "frigate-night-replay" / "manifest.json").read_text())
        wall_started_at = dt.datetime.fromisoformat(manifest.get("replay_started_at", manifest["container_started_at"]).replace("Z", "+00:00")).timestamp()
        replay_duration = int(manifest.get("replay_duration_seconds", duration))
    except (OSError, ValueError, KeyError):
        wall_started_at = started_at
        replay_duration = duration
    started_at = wall_started_at
    prepared_duration, timelines = prepared_timelines()
    if prepared_duration > 0:
        replay_duration = max(1, int(prepared_duration + 0.999))

    while not stopping:
        if cancellation_requested(path):
            stop_replay()
            job.update(status="cancelled", phase="cancelled", error="Cancelled by user. Prepared cameras were kept so this job can resume.")
            save(path, job)
            return
        elapsed = time.time() - started_at
        job["progress"] = min(99, elapsed * 100 / max(1, replay_duration))
        job["events"] = max(int(job.get("events", 0)), store_events(job, wall_started_at, timelines))
        if elapsed >= min(35, max(15, replay_duration / 4)):
            error = replay_error()
            if error:
                stop_replay()
                job.update(status="failed", phase="failed", error=error)
                save(path, job)
                return
        save(path, job)
        # Allow Frigate a short tail to close active tracks, but stop before its
        # watchdog can restart the finite file and duplicate detections.
        if elapsed >= replay_duration + 5:
            break
        time.sleep(POLL_SECONDS)

    if stopping:
        stop_replay()
        job.update(status="pending", phase="waiting", progress=0, error="Worker restarted; prepared cameras were kept and the job will resume automatically.")
    else:
        job.update(phase="extracting", progress=99, events=max(int(job.get("events", 0)), store_events(job, wall_started_at, timelines)))
        save(path, job)
        evidence = subprocess.run(
            [str(ROOT / "scripts" / "export-backfill-evidence.py"), str(job["id"])],
            cwd=ROOT, text=True, capture_output=True, check=False,
        )
        try:
            evidence_progress = json.loads((QUEUE / f"{job['id']}.evidence.json").read_text())
            results = evidence_progress.get("results", [])
            job["evidenceReady"] = sum(item.get("status") == "ready" for item in results if isinstance(item, dict))
            job["evidenceFailed"] = sum(item.get("status") == "failed" for item in results if isinstance(item, dict))
        except (OSError, ValueError, TypeError):
            job["evidenceReady"] = 0
            job["evidenceFailed"] = 1 if evidence.returncode else 0
        if evidence.returncode:
            job["evidenceWarning"] = "Some recovered events could not be exported before the NVR recording expired. Event metadata was retained."
        else:
            job.pop("evidenceWarning", None)
        job.update(status="completed", phase="completed", progress=100)
    save(path, job)


def request_stop(_signum: int, _frame: object) -> None:
    global stopping
    stopping = True


def main() -> int:
    QUEUE.mkdir(parents=True, exist_ok=True)
    LOCK.touch(mode=0o644, exist_ok=True)
    with LOCK.open("r+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("A backfill worker is already running", flush=True)
            return 1
        signal.signal(signal.SIGTERM, request_stop)
        signal.signal(signal.SIGINT, request_stop)
        print(f"Watching {QUEUE}", flush=True)
        while not stopping:
            jobs = pending_jobs()
            if jobs:
                path, job = jobs[0]
                print(f"Starting {job['id']} ({','.join(job['cameras'])})", flush=True)
                try:
                    run(path, job)
                except Exception as error:  # keep the queue alive after one bad job
                    stop_replay()
                    job.update(status="failed", phase="failed", error=f"Worker error: {error}")
                    save(path, job)
            else:
                time.sleep(POLL_SECONDS)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
