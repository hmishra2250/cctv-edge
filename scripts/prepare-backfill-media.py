#!/usr/bin/env python3
"""Download an exact NVR archive interval into bounded local replay files."""

from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.parse


sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import camera_config  # noqa: E402

# camera id -> (NVR channel, environment variable that names its replay file)
CAMERAS = {
    camera["id"]: (camera["channel"], f"REPLAY_{camera['id'].upper()}_SOURCE")
    for camera in camera_config.load()
}
ROOT = pathlib.Path(__file__).resolve().parent.parent
INPUT = ROOT / "data" / "frigate-night-replay" / "input"


def atomic_json(path: pathlib.Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(value, indent=2) + "\n")
    temporary.replace(path)


class ProgressReporter:
    def __init__(self, cameras: list[str]) -> None:
        self.path = pathlib.Path(os.environ["BACKFILL_PROGRESS_FILE"]) if os.environ.get("BACKFILL_PROGRESS_FILE") else None
        self.order = cameras
        self.preparation_started = float(os.environ.get("BACKFILL_RESUME_AFTER", "0") or 0) or time.time()
        self.cameras = {
            camera: {
                "camera": camera, "status": "pending", "segmentsDownloaded": 0,
                "segmentsTotal": 0, "segmentsSkipped": 0, "bytesDownloaded": 0,
            }
            for camera in cameras
        }
        if self.path:
            try:
                previous = json.loads(self.path.read_text())
                previous_cameras = {
                    item["camera"]: item for item in previous.get("cameras", [])
                    if isinstance(item, dict) and item.get("camera") in self.cameras
                }
                if set(previous_cameras) == set(cameras):
                    for camera in cameras:
                        self.cameras[camera].update(previous_cameras[camera])
            except (OSError, ValueError, TypeError):
                pass
        self.write()

    def update(self, camera: str, status: str, **values: object) -> None:
        now = time.time()
        item = self.cameras[camera]
        if status != item.get("status"):
            item["stageStartedAt"] = now
            item.pop("stageProgress", None)
            item.pop("etaSeconds", None)
        if status != "pending" and not item.get("startedAt"):
            item["startedAt"] = now
        item.update(status=status, **values)
        started_at = float(item.get("startedAt") or now)
        stage_started_at = float(item.get("stageStartedAt") or now)
        item["elapsedSeconds"] = max(0, now - started_at)
        item["stageElapsedSeconds"] = max(0, now - stage_started_at)
        if status == "downloading" and int(item.get("segmentsTotal") or 0) > 0:
            item["stageProgress"] = min(1, int(item.get("segmentsDownloaded") or 0) / int(item["segmentsTotal"]))
        stage_progress = float(item.get("stageProgress") or 0)
        if status in {"downloading", "assembling"} and stage_progress > 0.005:
            item["etaSeconds"] = max(0, item["stageElapsedSeconds"] * (1 - stage_progress) / stage_progress)
        if status == "ready":
            item.update(stageProgress=1.0, etaSeconds=0, completedAt=now)
        self.write()

    def write(self) -> None:
        if not self.path:
            return
        weights = {"pending": 0.0, "discovering": 0.04, "downloading": 0.1, "assembling": 0.9, "ready": 1.0}
        fractions = []
        for camera in self.order:
            item = self.cameras[camera]
            fraction = weights.get(str(item["status"]), 0.0)
            if item["status"] == "downloading" and int(item["segmentsTotal"]) > 0:
                fraction += 0.75 * min(1, int(item["segmentsDownloaded"]) / int(item["segmentsTotal"]))
            elif item["status"] == "assembling":
                fraction += 0.1 * min(1, float(item.get("stageProgress") or 0))
            fractions.append(fraction)
        current = next((camera for camera in self.order if self.cameras[camera]["status"] not in {"pending", "ready"}), None)
        now = time.time()
        progress = 100 * sum(fractions) / max(1, len(fractions))
        elapsed = max(0, now - self.preparation_started)
        preparation_eta = elapsed * (100 - progress) / progress if progress > 0.5 else None
        analysis_seconds = max(
            (float(self.cameras[camera].get("replaySeconds") or 0) for camera in self.order), default=0,
        )
        total_eta = (preparation_eta + analysis_seconds) if preparation_eta is not None and analysis_seconds else None
        atomic_json(self.path, {
            "updatedAt": dt.datetime.fromtimestamp(now, dt.timezone.utc).isoformat().replace("+00:00", "Z"),
            "currentCamera": current,
            "completedCameras": sum(self.cameras[camera]["status"] == "ready" for camera in self.order),
            "totalCameras": len(self.order),
            "progress": progress,
            "elapsedSeconds": elapsed,
            "etaSeconds": preparation_eta,
            "analysisSeconds": analysis_seconds or None,
            "totalEtaSeconds": total_eta,
            "estimatedCompletionAt": (
                dt.datetime.fromtimestamp(now + total_eta, dt.timezone.utc).isoformat().replace("+00:00", "Z")
                if total_eta is not None else None
            ),
            "cameras": [self.cameras[camera] for camera in self.order],
        })


def run_ffmpeg_with_progress(
    command: list[str], camera: str, duration: float, reporter: ProgressReporter,
) -> subprocess.CompletedProcess[str]:
    """Run an encode while publishing FFmpeg media-time progress once per second."""
    process = subprocess.Popen(
        command[:-1] + ["-progress", "pipe:1", "-nostats", command[-1]],
        text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    assert process.stdout is not None
    last_report = 0.0
    for line in process.stdout:
        key, separator, value = line.strip().partition("=")
        if not separator or key != "out_time_us":
            continue
        try:
            media_seconds = int(value) / 1_000_000
        except ValueError:
            continue
        now = time.monotonic()
        if now - last_report >= 1 or media_seconds >= duration:
            reporter.update(camera, "assembling", stageProgress=min(0.999, media_seconds / max(0.001, duration)))
            last_report = now
    stderr = process.stderr.read() if process.stderr else ""
    returncode = process.wait()
    if returncode == 0:
        reporter.update(camera, "assembling", stageProgress=1.0, etaSeconds=0)
    return subprocess.CompletedProcess(command, returncode, "", stderr)


def query(action: str, **params: str) -> str:
    values = {"action": action, **params}
    # This firmware rejects '+' for spaces even though it is legal form encoding.
    return "&".join(f"{urllib.parse.quote(key)}={urllib.parse.quote(str(value))}" for key, value in values.items())


def curl(url: str, output: pathlib.Path | None = None) -> str:
    username = os.environ.get("NVR_USERNAME") or os.environ["CCTV_USERNAME"]
    password = os.environ.get("NVR_PASSWORD") or os.environ["CCTV_PASSWORD"]
    if "\n" in username or "\n" in password:
        raise RuntimeError("NVR credentials contain an unsupported newline")
    credential = f"{username}:{password}".replace("\\", "\\\\").replace('"', '\\"')
    # Send credentials over stdin rather than argv so a long archive download
    # never exposes the recorder password in process listings.
    command = ["curl", "--config", "-", "--globoff", "--digest", "-fsS", "--retry", "2", "--connect-timeout", "10"]
    if output:
        command += ["-o", str(output)]
    command.append(url)
    result = subprocess.run(command, input=f'user = "{credential}"\n', text=True, capture_output=True, check=False)
    if result.returncode:
        detail = result.stderr.strip() if isinstance(result.stderr, str) else "download failed"
        raise RuntimeError(f"NVR archive request failed: {detail[-400:]}")
    return result.stdout if isinstance(result.stdout, str) else ""


def recordings(host: str, channel: int, start: dt.datetime, end: dt.datetime) -> list[dict[str, str]]:
    base = f"http://{host}/cgi-bin/mediaFileFind.cgi"
    created = curl(f"{base}?{query('factory.create')}")
    handle = created.replace("\r", "").strip().removeprefix("result=")
    if not handle.isdigit():
        raise RuntimeError("NVR did not create an archive finder")
    try:
        started = curl(f"{base}?{query('findFile', object=handle, **{
            'condition.Channel': str(channel),
            'condition.StartTime': start.strftime('%Y-%m-%d %H:%M:%S'),
            'condition.EndTime': end.strftime('%Y-%m-%d %H:%M:%S'),
        })}")
        if not started.startswith("OK"):
            raise RuntimeError("NVR rejected the archive search")
        found: list[dict[str, str]] = []
        while len(found) < 5000:
            body = curl(f"{base}?{query('findNextFile', object=handle, count='100')}")
            count = int(next((line.split("=", 1)[1] for line in body.splitlines() if line.startswith("found=")), "0"))
            items: dict[int, dict[str, str]] = {}
            for line in body.splitlines():
                if not line.startswith("items[") or "=" not in line:
                    continue
                left, value = line.split("=", 1)
                index = int(left.split("[", 1)[1].split("]", 1)[0])
                key = left.split("].", 1)[1]
                items.setdefault(index, {})[key] = value.rstrip("\r")
            found.extend(items[index] for index in sorted(items))
            if count == 0:
                break
        return sorted(
            [item for item in found if item.get("FilePath") and item.get("StartTime") and item.get("EndTime")],
            key=lambda item: item["StartTime"],
        )
    finally:
        for action in ("close", "destroy"):
            try:
                curl(f"{base}?{query(action, object=handle)}")
            except RuntimeError:
                pass


def parse_time(value: str) -> dt.datetime:
    return dt.datetime.strptime(value, "%Y-%m-%d %H:%M:%S")


def prepare_camera(
    host: str, camera: str, channel: int, start: dt.datetime, end: dt.datetime,
    reporter: ProgressReporter, motion_only: bool = False,
) -> tuple[pathlib.Path, list[dict[str, object]]]:
    previous_progress = reporter.cameras[camera].copy()
    reporter.update(camera, "discovering")
    items = recordings(host, channel, start, end)
    if motion_only:
        items = [
            item for item in items
            if item.get("Flags[0]") == "Event" or "[M]" in item.get("FilePath", "")
        ]
    if not items:
        kind = "motion recording" if motion_only else "recording"
        raise RuntimeError(f"No retained NVR {kind} covers {camera} in the requested interval")
    planned: list[tuple[dict[str, str], dt.datetime, dt.datetime, dt.datetime]] = []
    covered_until = start
    for item in items:
        item_start = parse_time(item["StartTime"])
        item_end = parse_time(item["EndTime"])
        # Motion recordings can overlap because of recorder pre/post capture.
        # Clamp the next piece so the same wall-clock instant is not inferred twice.
        piece_start = max(start, item_start, covered_until)
        piece_end = min(end, item_end)
        if piece_end <= piece_start:
            continue
        planned.append((item, item_start, piece_start, piece_end))
        covered_until = piece_end

    if not planned:
        raise RuntimeError(f"No retained NVR recording overlaps {camera} in the requested interval")

    planned_timeline: list[dict[str, object]] = []
    planned_replay_seconds = 0.0
    for _item, _file_start, piece_start, piece_end in planned:
        duration = (piece_end - piece_start).total_seconds()
        planned_timeline.append({
            "replayStart": planned_replay_seconds,
            "replayEnd": planned_replay_seconds + duration,
            "sourceStart": piece_start.isoformat(),
            "sourceEnd": piece_end.isoformat(),
        })
        planned_replay_seconds += duration

    output = INPUT / f"{camera}.mkv"
    timeline_path = INPUT / f".{camera}.timeline.json"
    resume_after = float(os.environ.get("BACKFILL_RESUME_AFTER", "0") or 0)
    if resume_after and output.exists() and output.stat().st_mtime >= resume_after:
        probe = subprocess.run([
            "ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(output),
        ], text=True, capture_output=True, check=False)
        try:
            output_duration = float(probe.stdout.strip())
        except ValueError:
            output_duration = 0
        # The final output is atomically renamed, so any probeable file newer
        # than this job attempt is a completed checkpoint. Do not compare it
        # with the unfiltered plan: intentionally skipped corrupt recorder
        # segments make a correct output shorter than that plan.
        if probe.returncode == 0 and output_duration >= 0.5:
            try:
                saved_timeline = json.loads(timeline_path.read_text())
                timeline = saved_timeline["timeline"]
                if not isinstance(timeline, list) or not timeline:
                    raise ValueError("empty timeline")
            except (OSError, ValueError, TypeError, KeyError):
                # Older checkpoints predate timeline sidecars. Preserve the
                # completed media and distribute its replay clock across the
                # known source intervals; new checkpoints retain exact maps.
                ratio = output_duration / max(0.001, planned_replay_seconds)
                timeline = []
                replay_offset = 0.0
                for item in planned_timeline:
                    scaled_duration = (float(item["replayEnd"]) - float(item["replayStart"])) * ratio
                    timeline.append({
                        "replayStart": replay_offset,
                        "replayEnd": replay_offset + scaled_duration,
                        "sourceStart": item["sourceStart"],
                        "sourceEnd": item["sourceEnd"],
                    })
                    replay_offset += scaled_duration
                atomic_json(timeline_path, {
                    "timeline": timeline, "replaySeconds": output_duration, "approximate": True,
                })
            logical_duration = float(timeline[-1]["replayEnd"])
            reporter.update(
                camera, "ready", segmentsDownloaded=len(planned), segmentsTotal=len(planned),
                segmentsSkipped=int(previous_progress.get("segmentsSkipped") or 0),
                bytesDownloaded=output.stat().st_size, replaySeconds=logical_duration, resumedCheckpoint=True,
            )
            return output, timeline

    raw = INPUT / f".{camera}-raw"
    raw.mkdir(parents=True, exist_ok=True)
    for old in raw.iterdir():
        if old.is_file():
            old.unlink()

    files: list[pathlib.Path] = []
    selected: list[tuple[pathlib.Path, dt.datetime, dt.datetime, dt.datetime]] = []
    downloaded_bytes = 0
    skipped_segments = 0
    reporter.update(camera, "downloading", segmentsDownloaded=0, segmentsTotal=len(planned), bytesDownloaded=0)
    for index, (item, item_start, piece_start, piece_end) in enumerate(planned):
        target = raw / f"{index:05d}.dav"
        url = f"http://{host}/cgi-bin/RPC_Loadfile{item['FilePath']}"
        curl(url, target)
        if target.stat().st_size < 1024:
            raise RuntimeError(f"NVR returned an empty archive file for {camera}")
        # FFmpeg's native DHAV demuxer cannot seek, so concat inpoint/outpoint
        # fails with EPERM on the downloaded .dav file. A lossless remux gives
        # it a seekable timestamp index without decoding the full-resolution
        # video or altering evidence frames.
        seekable = raw / f"{index:05d}.mkv"
        remux = subprocess.run([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-fflags", "+genpts+discardcorrupt",
            "-i", str(target), "-map", "0:v:0", "-an", "-c:v", "copy", "-avoid_negative_ts", "make_zero", str(seekable),
        ], text=True, capture_output=True, check=False)
        if remux.returncode or not seekable.exists() or seekable.stat().st_size < 1024:
            skipped_segments += 1
            print(f"Skipping unreadable {camera} archive segment {index + 1}/{len(planned)}", file=sys.stderr, flush=True)
            target.unlink(missing_ok=True)
            seekable.unlink(missing_ok=True)
            reporter.update(
                camera, "downloading", segmentsDownloaded=index + 1, segmentsTotal=len(planned),
                segmentsSkipped=skipped_segments, bytesDownloaded=downloaded_bytes,
                replaySeconds=planned_replay_seconds,
            )
            continue
        files.extend((target, seekable))
        selected.append((seekable, item_start, piece_start, piece_end))
        downloaded_bytes += target.stat().st_size
        reporter.update(
            camera, "downloading", segmentsDownloaded=index + 1, segmentsTotal=len(planned),
            segmentsSkipped=skipped_segments, bytesDownloaded=downloaded_bytes,
            replaySeconds=planned_replay_seconds,
        )

    if not selected:
        raise RuntimeError(f"Every retained NVR recording was unreadable for {camera} in the requested interval")

    concat = raw / "files.ffconcat"
    directives = ["ffconcat version 1.0\n"]
    timeline: list[dict[str, object]] = []
    replay_offset = 0.0
    for path, file_start, piece_start, piece_end in selected:
        inpoint = (piece_start - file_start).total_seconds()
        outpoint = (piece_end - file_start).total_seconds()
        duration = (piece_end - piece_start).total_seconds()
        directives.extend((
            f"file '{path}'\n", f"inpoint {inpoint:.3f}\n", f"outpoint {outpoint:.3f}\n", f"duration {duration:.3f}\n",
        ))
        timeline.append({
            "replayStart": replay_offset,
            "replayEnd": replay_offset + duration,
            "sourceStart": piece_start.isoformat(),
            "sourceEnd": piece_end.isoformat(),
        })
        replay_offset += duration
    concat.write_text("".join(directives))
    temporary = INPUT / f".{camera}.mkv.tmp"
    reporter.update(
        camera, "assembling", segmentsDownloaded=len(planned), segmentsTotal=len(planned),
        segmentsSkipped=skipped_segments, bytesDownloaded=downloaded_bytes, replaySeconds=replay_offset,
    )
    preamble = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-fflags", "+genpts+discardcorrupt"]
    concat_input = ["-f", "concat", "-safe", "0", "-i", str(concat)]
    output_args = [
        "-map", "0:v:0", "-an", "-t", f"{replay_offset:.3f}", "-avoid_negative_ts", "make_zero",
    ]
    # Produce a small, exact 2 FPS inference proxy. QSV handles normal 1080p
    # recorder files quickly; software decode is a compatibility fallback for
    # unusual DAV headers/dimensions. Frigate still runs inference on OpenVINO.
    qsv = preamble + [
        "-init_hw_device", "qsv=hw:/dev/dri/renderD128", "-filter_hw_device", "hw",
        "-hwaccel", "qsv", "-hwaccel_output_format", "qsv",
    ] + concat_input + output_args + [
        "-vf", "vpp_qsv=framerate=2:w=640:h=360:format=nv12", "-c:v", "h264_qsv", "-global_quality", "26",
        "-f", "matroska", str(temporary),
    ]
    result = run_ffmpeg_with_progress(qsv, camera, replay_offset, reporter)
    if result.returncode:
        software = preamble + concat_input + output_args + [
            "-vf", "fps=2,scale=640:360", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28",
            "-f", "matroska", str(temporary),
        ]
        result = run_ffmpeg_with_progress(software, camera, replay_offset, reporter)
    if result.returncode or not temporary.exists() or temporary.stat().st_size < 1024:
        raise RuntimeError(f"Could not assemble {camera} archive media: {result.stderr.strip()[-500:]}")
    temporary.replace(output)
    output.chmod(0o644)
    atomic_json(timeline_path, {
        "timeline": timeline, "replaySeconds": replay_offset, "approximate": False,
    })
    for path in files + [concat]:
        path.unlink(missing_ok=True)
    raw.rmdir()
    reporter.update(
        camera, "ready", segmentsDownloaded=len(planned), segmentsTotal=len(planned),
        segmentsSkipped=skipped_segments, bytesDownloaded=output.stat().st_size, replaySeconds=replay_offset,
        resumedCheckpoint=False,
    )
    return output, timeline


def pad_camera(output: pathlib.Path, current: float, target: float) -> None:
    """Keep short sparse cameras alive while longer selected cameras replay."""
    if target - current < 0.5:
        return
    probe = subprocess.run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(output),
    ], text=True, capture_output=True, check=False)
    try:
        physical_duration = float(probe.stdout.strip())
    except ValueError:
        physical_duration = 0
    if probe.returncode == 0 and physical_duration >= target - 0.5:
        return
    temporary = INPUT / f".{output.stem}.pad.mkv.tmp"
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(output),
        "-vf", f"tpad=stop_mode=add:stop_duration={target - current:.3f}:color=black",
        "-t", f"{target:.3f}", "-an", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28",
        "-f", "matroska", str(temporary),
    ]
    result = subprocess.run(command, text=True, capture_output=True, check=False)
    if result.returncode or not temporary.exists() or temporary.stat().st_size < 1024:
        raise RuntimeError(f"Could not pad {output.stem} replay media: {result.stderr.strip()[-500:]}")
    temporary.replace(output)
    output.chmod(0o644)


def main() -> int:
    if len(sys.argv) not in (4, 5):
        raise SystemExit("Usage: prepare-backfill-media.py START END camera_id,... [all|motion]")
    start = dt.datetime.strptime(sys.argv[1], "%Y_%m_%d_%H_%M_%S")
    end = dt.datetime.strptime(sys.argv[2], "%Y_%m_%d_%H_%M_%S")
    selected = sys.argv[3].split(",")
    archive_mode = sys.argv[4] if len(sys.argv) == 5 else "all"
    if archive_mode not in {"all", "motion"}:
        raise SystemExit("Archive mode must be all or motion")
    unknown = set(selected) - set(CAMERAS)
    if unknown:
        raise SystemExit(f"Unknown cameras: {','.join(sorted(unknown))}")
    host = os.environ["NVR_HOST"]
    INPUT.mkdir(parents=True, exist_ok=True)
    job_id = os.environ.get("BACKFILL_JOB_ID", "manual")
    active = {
        "jobId": job_id, "start": start.isoformat(), "end": end.isoformat(),
        "cameras": selected, "archiveMode": archive_mode,
    }
    active_path = INPUT / "active-job.json"
    try:
        previous_active = json.loads(active_path.read_text())
    except (OSError, ValueError):
        previous_active = None
    if previous_active != active:
        for candidate in INPUT.iterdir():
            if candidate.is_file() and (candidate.suffix == ".mkv" or candidate.name.startswith(".")):
                candidate.unlink(missing_ok=True)
            elif candidate.is_dir() and candidate.name.startswith("."):
                for child in candidate.iterdir():
                    if child.is_file():
                        child.unlink()
                candidate.rmdir()
        os.environ["BACKFILL_RESUME_AFTER"] = str(time.time())
    atomic_json(active_path, active)
    reporter = ProgressReporter(selected)
    sources = {variable: "/input/disabled.mkv" for _, variable in CAMERAS.values()}
    enabled = {f"REPLAY_{camera.upper()}": False for camera in CAMERAS}
    summary = []
    for camera in selected:
        channel, variable = CAMERAS[camera]
        print(f"Preparing {camera} from NVR archive...", flush=True)
        output, timeline = prepare_camera(host, camera, channel, start, end, reporter, motion_only=archive_mode == "motion")
        sources[variable] = f"/input/{output.name}"
        enabled[f"REPLAY_{camera.upper()}"] = True
        summary.append({
            "camera": camera,
            "bytes": output.stat().st_size,
            "replayDuration": timeline[-1]["replayEnd"],
            "timeline": timeline,
        })
    replay_duration = max((float(item["replayDuration"]) for item in summary), default=0)
    for item in summary:
        output = INPUT / f"{item['camera']}.mkv"
        pad_camera(output, float(item["replayDuration"]), replay_duration)
        item["bytes"] = output.stat().st_size
    exports = {**sources, **{key: str(value).lower() for key, value in enabled.items()}}
    (INPUT / "sources.env").write_text("".join(f"export {key}={value}\n" for key, value in exports.items()))
    (INPUT / "prepared.json").write_text(json.dumps({
        "start": start.isoformat(), "end": end.isoformat(), "archiveMode": archive_mode,
        "replayDuration": replay_duration, "files": summary,
    }, indent=2) + "\n")
    print(json.dumps(summary), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
