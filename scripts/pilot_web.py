#!/usr/bin/env python3
"""Start an isolated loopback pilot against an existing local CCTV Edge gateway."""
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import urllib.request

ROOT = Path(__file__).resolve().parent.parent


def main():
    settings = subprocess.check_output([
        "docker", "inspect", "-f", "{{json .Config.Env}}", "cctv-edge-app-1"
    ], text=True)
    config = dict(pair.split("=", 1) for pair in json.loads(settings) if "=" in pair)
    if not all(config.get(key) for key in ("APP_USERNAME", "APP_PASSWORD")):
        raise SystemExit("The existing dashboard needs configured credentials")
    gateway = "http://127.0.0.1:1984"
    with urllib.request.urlopen(gateway + "/api/streams", timeout=5) as response:
        streams = json.load(response)
    ids = sorted(stream[:-4] for stream in streams if re.fullmatch("[a-z0-9][a-z0-9_]*_low", stream)
                 and stream[:-4] + "_high" in streams)
    if not ids:
        raise SystemExit("No paired high and low aliases in the running gateway")
    state = ROOT / "data" / "pilot"
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    labels = state / "labels.json"
    labels.write_text(json.dumps({"cameras": [
        {"id": name, "name": f"Camera {index}", "channel": index}
        for index, name in enumerate(ids, 1)
    ]}))
    env = {
        "PATH": os.environ["PATH"], "HOME": os.environ["HOME"],
        "APP_USERNAME": config["APP_USERNAME"], "APP_PASSWORD": config["APP_PASSWORD"],
        "APP_SESSION_SECRET": secrets.token_urlsafe(40), "GATEWAY_READ_ONLY": "true",
        "GO2RTC_INTERNAL_URL": gateway, "CAMERAS_FILE": str(labels),
        "TIME_ZONE": config.get("TIME_ZONE") or "Asia/Kolkata",
        "SITE_EXPECTED_SSID": os.environ.get("SITE_EXPECTED_SSID", ""),
        "EDGE_LOCAL_SUMMARY": os.environ.get("EDGE_LOCAL_SUMMARY", "false"),
        "NODE_ENV": "production", "NEXT_TELEMETRY_DISABLED": "1",
        "BACKFILL_QUEUE_DIR": str(state / "queue"), "HOSTNAME": "127.0.0.1", "PORT": "3188",
    }
    os.chdir(ROOT / "apps" / "web" / ".next" / "standalone")
    os.execvpe("node", ["node", "server.js"], env)


if __name__ == "__main__":
    main()
