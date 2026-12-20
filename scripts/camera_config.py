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
from urllib.parse import quote, urlsplit

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_PATH = ROOT / "config" / "cameras.json"
ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_]{0,40}$")
HOST_PATTERN = re.compile(r"^[A-Za-z0-9.-]{1,253}$")
MARKER = re.compile(r"^(?P<indent>[ ]*)# @cameras:(?P<kind>go2rtc|frigate|replay)\s*$")
RESERVED_FRIGATE_KEYS = {"enabled", "ffmpeg"}
ENV_VARIABLE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _rtsp_url(value: object, where: str) -> str:
    # Resolve only explicit ${NAME} references before quoting as YAML. Report
    # the field name, never a URL that may contain a camera password.
    if not isinstance(value, str):
        raise SystemExit(f"{where} must be an RTSP URL")

    def expand(match):
        name = match[1]
        if not os.environ.get(name):
            raise SystemExit(f"{where}: missing environment variable {name}")
        return os.environ[name]

    value = ENV_VARIABLE.sub(expand, value)
    try:
        parsed = urlsplit(value)
        valid = parsed.scheme in {"rtsp", "rtsps"} and parsed.hostname and parsed.port != 0
    except ValueError:
        valid = False
    if not valid or re.search(r"[\s\x00-\x1f\x7f]", value) or "${" in value or "#" in value:
        raise SystemExit(f"{where} must be an RTSP URL without whitespace, fragments or unresolved variables")
    return value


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
        if not isinstance(camera_id, str) or not ID_PATTERN.fullmatch(camera_id):
            raise SystemExit(f"{where}: id must use lowercase letters, digits and underscores")
        if isinstance(channel, bool) or not isinstance(channel, int) or channel < 1:
            raise SystemExit(f"{where}: channel must be the NVR channel number (1 or higher)")
        explicit_main = item.get("rtsp_main")
        if explicit_main is None and (not isinstance(host, str) or not HOST_PATTERN.fullmatch(host)):
            raise SystemExit(f"{where}: provide host or rtsp_main")
        if host is not None and (not isinstance(host, str) or not HOST_PATTERN.fullmatch(host)):
            raise SystemExit(f"{where}: host must be the camera's IP address or hostname")
        for field in ("rtsp_main", "rtsp_sub"):
            if field in item:
                value = item[field]
                # Environment values are resolved only when rendering service
                # config. Labels and archive scripts need no camera credentials.
                if not isinstance(value, str) or not value:
                    raise SystemExit(f"{where}: {field} must be a non-empty RTSP URL")
                if not ENV_VARIABLE.search(value):
                    _rtsp_url(value, f"{where}: {field}")
        detect_stream = item.get("detect_stream", "high")
        if not isinstance(detect_stream, str) or detect_stream not in {"high", "low"}:
            raise SystemExit(f"{where}: detect_stream must be high or low")
        if explicit_main is None and "rtsp_sub" in item:
            raise SystemExit(f"{where}: rtsp_sub requires rtsp_main")
        if explicit_main is not None and detect_stream == "low" and "rtsp_sub" not in item:
            raise SystemExit(f"{where}: low detection requires rtsp_sub")
        codec = item.get("video_codec", "h265")
        if not isinstance(codec, str) or codec not in {"h264", "h265"}:
            raise SystemExit(f"{where}: video_codec must be h264 or h265")
        hwaccel = item.get("hwaccel", "qsv")
        if not isinstance(hwaccel, str) or hwaccel not in {"qsv", "vaapi", "software"}:
            raise SystemExit(f"{where}: hwaccel must be qsv, vaapi or software")
        rtsp_channel = item.get("rtsp_channel", 1)
        if isinstance(rtsp_channel, bool) or not isinstance(rtsp_channel, int) or rtsp_channel < 1:
            raise SystemExit(f"{where}: rtsp_channel must be 1 or higher")
        if camera_id in seen_ids:
            raise SystemExit(f"{where}: duplicate id {camera_id}")
        if channel in seen_channels:
            raise SystemExit(f"{where}: duplicate channel {channel}")
        name = item.get("name") or f"Camera {channel}"
        if not isinstance(name, str):
            raise SystemExit(f"{where}: name must be text")
        frigate = item.get("frigate") or {}
        if (not isinstance(frigate, dict) or RESERVED_FRIGATE_KEYS & set(frigate)
                or any(not isinstance(key, str) or not re.fullmatch(r"[a-z][a-z0-9_]*", key) for key in frigate)):
            raise SystemExit(f"{where}: frigate must be an object without enabled or ffmpeg keys")
        seen_ids.add(camera_id)
        seen_channels.add(channel)
        cameras.append({
            "id": camera_id, "name": name, "channel": channel, "host": host, "frigate": frigate,
            "detect_stream": detect_stream, "video_codec": codec, "hwaccel": hwaccel,
            "rtsp_channel": rtsp_channel,
            **{key: item[key] for key in ("rtsp_main", "rtsp_sub") if key in item},
        })
    return cameras


def _overrides(camera: dict, indent: str) -> list[str]:
    # JSON is valid YAML flow syntax, so per-camera Frigate settings (for
    # example a motion or object mask) pass through unchanged.
    return [f"{indent}  {key}: {json.dumps(value)}" for key, value in camera["frigate"].items()]


def _block(kind: str, camera: dict, indent: str) -> list[str]:
    cid = camera["id"]
    if kind == "go2rtc":
        if "rtsp_main" in camera:
            high = _rtsp_url(camera["rtsp_main"], f"{cid}: rtsp_main")
            low = _rtsp_url(camera.get("rtsp_sub", camera["rtsp_main"]), f"{cid}: rtsp_sub")
        else:
            for name in ("CCTV_USERNAME", "CCTV_PASSWORD"):
                if not os.environ.get(name):
                    raise SystemExit(f"{cid}: {name} is required for Dahua streams")
            user = quote(os.environ["CCTV_USERNAME"], safe="")
            password = quote(os.environ["CCTV_PASSWORD"], safe="")
            rtsp = f"rtsp://{user}:{password}@{camera['host']}:554/cam/realmonitor?channel={camera['rtsp_channel']}"
            high, low = f"{rtsp}&subtype=0", f"{rtsp}&subtype=1"
        copy_ids = {item.strip() for item in os.getenv("LIVE_H264_LOW_COPY", "").split(",")}
        low_video = (f"rtsp://127.0.0.1:8554/{cid}_low_src?video=h264#media=video"
                     if cid in copy_ids else f"ffmpeg:{cid}_low_src#video=h264")
        return [
            f"{indent}{cid}_low_src:",
            f"{indent}  - {json.dumps(low)}",
            f"{indent}{cid}_low:",
            f"{indent}  - {low_video}",
            f"{indent}{cid}_high_src:",
            f"{indent}  - {json.dumps(high)}",
            f"{indent}{cid}_high:",
            f"{indent}  - ffmpeg:{cid}_high_src#video=h264#width=1280",
        ]
    if kind == "frigate":
        # QSV must match the codec of the stream being decoded. A raw main
        # stream with record-only role is packet-copied without full decode.
        preset = {
            "software": "[]",
            "vaapi": "preset-vaapi",
            "qsv": f"preset-intel-qsv-{camera['video_codec']}",
        }[camera["hwaccel"]]
        inputs = [
            f"{indent}      - path: rtsp://go2rtc:8554/{cid}_high_src",
            f"{indent}        roles: [detect, record]",
        ]
        if camera["detect_stream"] == "low":
            inputs = [
                f"{indent}      - path: rtsp://go2rtc:8554/{cid}_low_src",
                f"{indent}        roles: [detect]",
                f"{indent}      - path: rtsp://go2rtc:8554/{cid}_high_src",
                f"{indent}        roles: [record]",
            ]
        return [
            f"{indent}{cid}:",
            f"{indent}  ffmpeg:",
            f"{indent}    hwaccel_args: {preset}",
            f"{indent}    inputs:",
            *inputs,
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
    if "@continuous-days" in template:
        days = os.environ.get("EDGE_CONTINUOUS_DAYS", "0")
        if not re.fullmatch(r"0|[1-9][0-9]{0,4}", days):
            raise SystemExit("EDGE_CONTINUOUS_DAYS must be 0 or a positive whole number up to five digits")
        template = template.replace("@continuous-days", days)
    # A hardware change must never change which stream supplies evidence.
    if "@openvino-device" in template:
        device = os.environ.get("EDGE_INFERENCE", "GPU")
        decode = os.environ.get("EDGE_DECODE", "camera")
        if device not in {"CPU", "GPU", "NPU"} or decode not in {"camera", "software"}:
            raise SystemExit("Use EDGE_INFERENCE=CPU|GPU|NPU and EDGE_DECODE=camera|software")
        if decode == "software":
            cameras = [dict(camera, hwaccel="software") for camera in cameras]
        template = template.replace("@openvino-device", device).replace(
            "@default-decoder", "[]" if decode == "software" else "preset-intel-qsv-h265")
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
