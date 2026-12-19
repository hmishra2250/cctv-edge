#!/usr/bin/env python3
"""Synthetic-only, isolated CCTV Edge authentication and MP4 proxy smoke test.

Run on the host that already has Docker, the pinned go2rtc image, FFmpeg,
synthetic fixtures, and an existing standalone Next.js build. No downloads.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
import socket
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request


def run(command, **kwargs):
    return subprocess.run(command, check=True, capture_output=True, text=True, **kwargs)


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def status(url):
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code


def wait_ready(url, process=None):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process is not None and process.poll() is not None:
            raise RuntimeError("Isolated web process exited before readiness")
        try:
            if status(url) == 200:
                return
        except (OSError, urllib.error.URLError):
            pass
        time.sleep(0.2)
    raise RuntimeError("Isolated service did not become ready")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path, required=True)
    parser.add_argument("--server", type=Path, required=True)
    parser.add_argument("--node", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--duration", type=int, default=20,
                        help="Capture seconds per high/low stream (16..30)")
    args = parser.parse_args()
    if not 16 <= args.duration <= 30:
        parser.error("duration must be between 16 and 30 seconds")
    fixtures = args.fixtures.expanduser().resolve()
    for path in [args.server, args.node, fixtures / "synthetic-high.mp4",
                 fixtures / "synthetic-low.mp4"]:
        if not path.expanduser().is_file():
            parser.error(f"Required local file is missing: {path}")
    for command in ("docker", "curl", "ffprobe", "ffmpeg"):
        if not shutil.which(command):
            parser.error(f"Required existing executable is missing: {command}")
    image = "alexxit/go2rtc:1.9.9"
    image_id = run(["docker", "image", "inspect", image, "--format", "{{.Id}}"], timeout=10).stdout.strip()
    name = "cctv-edge-synthetic-" + secrets.token_hex(5)
    gateway_port, web_port = free_port(), free_port()
    while web_port == gateway_port:
        web_port = free_port()
    gateway = f"http://127.0.0.1:{gateway_port}"
    base = f"http://127.0.0.1:{web_port}"
    result = {"synthetic_only": True, "image": image, "image_id": image_id,
              "checked_at_utc": datetime.now(timezone.utc).isoformat(),
              "node_version": run([str(args.node.expanduser().resolve()), "--version"], timeout=5).stdout.strip(),
              "fixture_sha256": {quality: hashlib.sha256(
                  (fixtures / f"synthetic-{quality}.mp4").read_bytes()).hexdigest()
                  for quality in ("high", "low")},
              "capture_seconds_per_stream": args.duration, "streams": [],
              "limitations": ["Synthetic H.264 fixtures only; no camera compatibility, concurrent capacity, WebRTC, HLS or browser playback coverage.",
                              "Tests the existing standalone build; does not rebuild source."]}
    process = None
    container_started = False
    with tempfile.TemporaryDirectory(prefix="cctv-edge-video-") as temporary:
        root = Path(temporary)
        config = root / "go2rtc.json"
        config.write_text(json.dumps({
            "api": {"listen": ":1984"}, "webrtc": {"listen": ""},
            "streams": {f"synthetic_{quality}":
                        f"ffmpeg:/fixtures/synthetic-{quality}.mp4#input=file#video=copy"
                        for quality in ("high", "low")}}))
        cameras = root / "cameras.json"
        cameras.write_text(json.dumps({"cameras": [
            {"id": "synthetic", "name": "Synthetic fixture", "channel": 1}]}))
        password = secrets.token_urlsafe(24)
        cookies = root / "cookies.txt"
        try:
            run(["docker", "run", "--pull=never", "--detach", "--name", name,
                 "--read-only", "--tmpfs", "/tmp:rw,noexec,nosuid,size=32m",
                 "--cap-drop=ALL", "--security-opt", "no-new-privileges",
                 "--publish", f"127.0.0.1:{gateway_port}:1984",
                 "--mount", f"type=bind,src={fixtures},dst=/fixtures,readonly",
                 "--mount", f"type=bind,src={config},dst=/config/go2rtc.json,readonly",
                 image, "go2rtc", "-c", "/config/go2rtc.json"], timeout=20)
            container_started = True
            wait_ready(gateway + "/api/streams")
            environment = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                           "HOME": os.environ.get("HOME", str(root)),
                           "NODE_ENV": "production", "HOSTNAME": "127.0.0.1",
                           "PORT": str(web_port), "APP_USERNAME": "synthetic-test",
                           "APP_PASSWORD": password,
                           "APP_SESSION_SECRET": secrets.token_hex(32),
                           "APP_COOKIE_SECURE": "false", "GATEWAY_READ_ONLY": "true",
                           "GO2RTC_INTERNAL_URL": gateway, "CAMERAS_FILE": str(cameras),
                           "NVR_HOST": "", "NVR_USERNAME": "", "NVR_PASSWORD": "",
                           "FRIGATE_INTERNAL_URL": "", "DATABASE_URL": ""}
            with (root / "web.log").open("w") as log:
                process = subprocess.Popen([str(args.node.expanduser().resolve()),
                                            str(args.server.expanduser().resolve())],
                                           env=environment, cwd=root, stdout=log,
                                           stderr=subprocess.STDOUT, start_new_session=True)
                wait_ready(base + "/login", process)
                route = base + "/api/streams/synthetic/api/stream.mp4"
                result["unauthorized_status"] = status(route + "?src=synthetic_low")
                if result["unauthorized_status"] != 401:
                    raise RuntimeError("Unauthenticated stream was not denied with 401")
                login = run(["curl", "--silent", "--show-error", "--max-time", "10",
                             "--cookie-jar", str(cookies), "--output", "/dev/null",
                             "--write-out", "%{http_code}", "--header",
                             "Content-Type: application/x-www-form-urlencoded",
                             "--data-binary", "@-", base + "/api/auth/login"],
                            input=urllib.parse.urlencode({"username": "synthetic-test", "password": password}),
                            timeout=15)
                result["login_status"] = int(login.stdout)
                if result["login_status"] != 303:
                    raise RuntimeError("Dummy account login did not return 303")
                invalid = run(["curl", "--silent", "--show-error", "--max-time", "5",
                               "--cookie", str(cookies), "--output", "/dev/null",
                               "--write-out", "%{http_code}", route + "?src=unlisted"], timeout=10)
                result["unlisted_stream_status"] = int(invalid.stdout)
                if result["unlisted_stream_status"] != 404:
                    raise RuntimeError("Unlisted stream was not rejected with 404")
                for quality in ("high", "low"):
                    media = root / (quality + ".mp4")
                    headers = root / (quality + ".headers")
                    started = time.monotonic()
                    capture = subprocess.run([
                        "curl", "--silent", "--show-error", "--max-time", str(args.duration),
                        "--cookie", str(cookies), "--dump-header", str(headers),
                        "--output", str(media), "--write-out", "%{http_code}",
                        route + f"?src=synthetic_{quality}"],
                        capture_output=True, text=True, timeout=args.duration + 5)
                    elapsed = time.monotonic() - started
                    if capture.returncode not in (0, 28) or capture.stdout != "200":
                        raise RuntimeError(f"Authenticated {quality} capture failed: HTTP {capture.stdout}, curl {capture.returncode}")
                    if elapsed < 16:
                        raise RuntimeError("Stream ended before crossing the former 15-second timeout")
                    probe = json.loads(run([
                        "ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
                        "-show_entries", "stream=codec_name,width,height,nb_read_frames",
                        "-of", "json", str(media)], timeout=15).stdout)["streams"][0]
                    decoded = run(["ffmpeg", "-v", "error", "-i", str(media), "-map", "0:v:0",
                                   "-frames:v", "10", "-f", "null", "-", "-progress", "pipe:1",
                                   "-nostats"], timeout=15)
                    frames = [int(line.split("=", 1)[1]) for line in decoded.stdout.splitlines()
                              if line.startswith("frame=")]
                    if not frames or max(frames) < 10 or int(probe.get("nb_read_frames", 0)) < 10:
                        raise RuntimeError(f"Insufficient decoded {quality} frames")
                    header_text = headers.read_text().lower()
                    result["streams"].append({"quality": quality, "http_status": 200,
                        "curl_exit": capture.returncode, "elapsed_seconds": round(elapsed, 3),
                        "captured_bytes": media.stat().st_size, "video": probe,
                        "ffmpeg_decoded_frames": max(frames),
                        "private_no_store": "private, no-store" in header_text,
                        "mp4_content_type": "video/mp4" in header_text})
            result["passed"] = True
        finally:
            if process is not None and process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=5)
            if container_started:
                run(["docker", "rm", "--force", name], timeout=15)
        result["cleanup_complete"] = True
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
