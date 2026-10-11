#!/usr/bin/env python3
"""Read the camera list from config/cameras.json, the one place it is set.

The config templates contain marker lines (``# @cameras:go2rtc``,
``# @cameras:frigate`` and ``# @cameras:replay``). ``render`` replaces each
marker with one block per configured camera. Other scripts import ``load``.

Usage:
  camera_config.py render TEMPLATE   print TEMPLATE with camera blocks filled in
  camera_config.py ids               print one camera id per line
  camera_config.py web-labels OUT    write the id/name/channel list the web app reads
"""

from __future__ import annotations

import json
import os
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_PATH = ROOT / "config" / "cameras.json"
ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_]{0,40}$")
HOST_PATTERN = re.compile(r"^[A-Za-z0-9.-]{1,253}$")
MARKER = re.compile(r"^(?P<indent>[ ]*)# @cameras:(?P<kind>go2rtc|frigate|replay)\s*$")
RESERVED_FRIGATE_KEYS = {"enabled", "ffmpeg"}


def config_path() -> pathlib.Path:
    return pathlib.Path(os.environ.get("CAMERAS_CONFIG") or DEFAULT_PATH)


def load(path: pathlib.Path | None = None) -> list[dict]:
    """Return the validated camera list, in file order."""
    path = path or config_path()
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        raise SystemExit(
            f"Missing {path}. Copy config/cameras.example.json to config/cameras.json and edit it."
        ) from None
    except ValueError as error:
        raise SystemExit(f"{path} is not valid JSON: {error}") from None

    items = data.get("cameras") if isinstance(data, dict) else None
    if not isinstance(items, list) or not items:
        raise SystemExit(f"{path} must contain a non-empty \"cameras\" list")

    cameras: list[dict] = []
    seen_ids: set[str] = set()
    seen_channels: set[int] = set()
    for index, item in enumerate(items, start=1):
        where = f"{path}: camera {index}"
        if not isinstance(item, dict):
            raise SystemExit(f"{where} must be an object")
        camera_id = item.get("id")
        channel = item.get("channel")
        host = item.get("host")
        if not isinstance(camera_id, str) or not ID_PATTERN.match(camera_id):
            raise SystemExit(f"{where}: id must use lowercase letters, digits and underscores")
        if isinstance(channel, bool) or not isinstance(channel, int) or channel < 1:
            raise SystemExit(f"{where}: channel must be the NVR channel number (1 or higher)")
        if not isinstance(host, str) or not HOST_PATTERN.match(host):
            raise SystemExit(f"{where}: host must be the camera's IP address or hostname")
        if camera_id in seen_ids:
            raise SystemExit(f"{where}: duplicate id {camera_id}")
        if channel in seen_channels:
            raise SystemExit(f"{where}: duplicate channel {channel}")
        name = item.get("name") or f"Camera {channel}"
        if not isinstance(name, str):
            raise SystemExit(f"{where}: name must be text")
        frigate = item.get("frigate") or {}
        if not isinstance(frigate, dict) or RESERVED_FRIGATE_KEYS & set(frigate):
            raise SystemExit(f"{where}: frigate must be an object without enabled or ffmpeg keys")
        seen_ids.add(camera_id)
        seen_channels.add(channel)
        cameras.append({"id": camera_id, "name": name, "channel": channel, "host": host, "frigate": frigate})
    return cameras


def _overrides(camera: dict, indent: str) -> list[str]:
    # JSON is valid YAML flow syntax, so per-camera Frigate settings (for
    # example a motion or object mask) pass through unchanged.
    return [f"{indent}  {key}: {json.dumps(value)}" for key, value in camera["frigate"].items()]


def _block(kind: str, camera: dict, indent: str) -> list[str]:
    cid = camera["id"]
    if kind == "go2rtc":
        rtsp = f"rtsp://${{CCTV_USERNAME_RTSP}}:${{CCTV_PASSWORD_RTSP}}@{camera['host']}:554/cam/realmonitor?channel=1"
        return [
            f"{indent}{cid}_low_src:",
            f"{indent}  - {rtsp}&subtype=1",
            f"{indent}{cid}_low:",
            f"{indent}  - ffmpeg:{cid}_low_src#video=h264",
            f"{indent}{cid}_high_src:",
            f"{indent}  - {rtsp}&subtype=0",
            f"{indent}{cid}_high:",
            f"{indent}  - ffmpeg:{cid}_high_src#video=h264#width=1280",
        ]
    if kind == "frigate":
        return [
            f"{indent}{cid}:",
            f"{indent}  ffmpeg:",
            f"{indent}    inputs:",
            f"{indent}      - path: rtsp://go2rtc:8554/{cid}_high_src",
            f"{indent}        roles: [detect, record]",
            *_overrides(camera, indent),
        ]
    variable = f"REPLAY_{cid.upper()}"
    return [
        f"{indent}{cid}_replay:",
        f"{indent}  enabled: ${{{variable}}}",
        f"{indent}  ffmpeg:",
        f"{indent}    inputs:",
        f"{indent}      - path: ${{{variable}_SOURCE}}",
        f"{indent}        input_args: -re",
        f"{indent}        roles: [detect, record]",
        *_overrides(camera, indent),
    ]


def render(template: str, cameras: list[dict]) -> str:
    output: list[str] = []
    for line in template.splitlines():
        match = MARKER.match(line)
        if not match:
            output.append(line)
            continue
        for camera in cameras:
            output.extend(_block(match["kind"], camera, match["indent"]))
    return "\n".join(output) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[1] == "render":
        sys.stdout.write(render(pathlib.Path(argv[2]).read_text(), load()))
        return 0
    if len(argv) == 2 and argv[1] == "ids":
        print("\n".join(camera["id"] for camera in load()))
        return 0
    if len(argv) == 3 and argv[1] == "web-labels":
        labels = [{key: camera[key] for key in ("id", "name", "channel")} for camera in load()]
        out = pathlib.Path(argv[2])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"cameras": labels}, indent=2) + "\n")
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
