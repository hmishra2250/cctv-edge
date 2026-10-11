#!/usr/bin/env bash
# Start a bounded, isolated high-resolution backfill over selected NVR channels.
set -euo pipefail

root="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
cd "$root"

if [[ $# -lt 2 || $# -gt 4 ]] || [[ ! "$1" =~ ^[0-9]{4}(_[0-9]{2}){5}$ ]] || [[ ! "$2" =~ ^[0-9]{4}(_[0-9]{2}){5}$ ]]; then
  echo "Usage: $0 YYYY_MM_DD_HH_MM_SS YYYY_MM_DD_HH_MM_SS [all|camera_id,...] [all|motion]" >&2
  exit 2
fi
if [[ ! -f .env ]]; then
  echo "Missing .env" >&2
  exit 1
fi

export NIGHT_REPLAY_START="$1"
export NIGHT_REPLAY_END="$2"
selection="${3:-all}"
archive_mode="${4:-all}"
if [[ "$archive_mode" != "all" && "$archive_mode" != "motion" ]]; then
  echo "Archive mode must be all or motion" >&2
  exit 2
fi
set -a
# shellcheck disable=SC1091
source .env
set +a
: "${CCTV_USERNAME:?CCTV_USERNAME is required}"
: "${CCTV_PASSWORD:?CCTV_PASSWORD is required}"
: "${NVR_HOST:?NVR_HOST is required}"
NVR_USERNAME="${NVR_USERNAME:-$CCTV_USERNAME}"
NVR_PASSWORD="${NVR_PASSWORD:-$CCTV_PASSWORD}"
export NVR_USERNAME NVR_PASSWORD

# One cheap authenticated request prevents a bad/temporarily locked account
# from turning into eight simultaneous RTSP retries. curl's exit status remains
# zero for HTTP 401, so validate the response code explicitly.
nvr_status="$(printf 'user = "%s:%s"\n' "$NVR_USERNAME" "$NVR_PASSWORD" | curl --config - --digest -sS -o /dev/null -w '%{http_code}' --max-time 10 \
  "http://$NVR_HOST/cgi-bin/magicBox.cgi?action=getSystemInfo" || true)"
if [[ ! "$nvr_status" =~ ^2 ]]; then
  echo "NVR authentication preflight failed (${nvr_status:-unreachable}); replay was not started" >&2
  exit 3
fi

mapfile -t camera_ids < <(python3 scripts/camera_config.py ids)
if [[ ${#camera_ids[@]} -eq 0 ]]; then
  echo "No cameras configured in config/cameras.json" >&2
  exit 1
fi
if [[ "$selection" == "all" ]]; then
  selection="$(IFS=,; echo "${camera_ids[*]}")"
fi
for camera in "${camera_ids[@]}"; do
  if [[ ",$selection," == *",$camera,"* ]]; then value=true; else value=false; fi
  variable="REPLAY_$(printf '%s' "$camera" | tr '[:lower:]' '[:upper:]')"
  export "$variable=$value"
done
if ! printf '%s\n' "${camera_ids[@]}" | grep -Fxq "${selection%%,*}"; then
  echo "Unknown camera selection: $selection" >&2
  exit 2
fi
IFS=',' read -r -a requested <<< "$selection"
for camera in "${requested[@]}"; do
  if ! printf '%s\n' "${camera_ids[@]}" | grep -Fxq "$camera"; then
    echo "Unknown camera: $camera" >&2
    exit 2
  fi
done

read -r duration source_start source_end < <(python3 - "$NIGHT_REPLAY_START" "$NIGHT_REPLAY_END" <<'PY'
import datetime as dt
import sys

fmt = "%Y_%m_%d_%H_%M_%S"
start = dt.datetime.strptime(sys.argv[1], fmt)
end = dt.datetime.strptime(sys.argv[2], fmt)
seconds = int((end - start).total_seconds())
if seconds <= 0 or seconds > 24 * 60 * 60:
    raise SystemExit("Replay interval must be between 1 second and 24 hours")
print(seconds, start.isoformat(), end.isoformat())
PY
)

mkdir -p config/generated data/frigate-night-replay
python3 scripts/prepare-backfill-media.py "$NIGHT_REPLAY_START" "$NIGHT_REPLAY_END" "$selection" "$archive_mode"
# shellcheck disable=SC1091
source data/frigate-night-replay/input/sources.env
replay_duration="$(python3 - <<'PY'
import json, math
with open('data/frigate-night-replay/input/prepared.json') as source:
    print(max(1, math.ceil(float(json.load(source)['replayDuration']))))
PY
)"
python3 scripts/camera_config.py render config/frigate-night-replay.yaml.template | envsubst > config/generated/frigate-night-replay.yaml
chmod 600 config/generated/frigate-night-replay.yaml

# Retire the previous safety timer before replacing its replay. Without this,
# an old timer could stop a later job that happens to be running.
if [[ -f data/frigate-night-replay/supervisor.pid ]]; then
  old_supervisor="$(cat data/frigate-night-replay/supervisor.pid 2>/dev/null || true)"
  if [[ "$old_supervisor" =~ ^[0-9]+$ ]] && kill -0 "$old_supervisor" 2>/dev/null; then
    kill "$old_supervisor" 2>/dev/null || true
  fi
fi
docker compose --profile night-replay up -d --force-recreate frigate-night-replay

container="$(docker compose --profile night-replay ps -q frigate-night-replay)"
started="$(docker inspect "$container" --format '{{.State.StartedAt}}')"
replay_started=""
for _ in $(seq 1 45); do
  if docker exec "$container" curl -fsS http://127.0.0.1:5000/api/stats 2>/dev/null | python3 -c \
    'import json,sys; d=json.load(sys.stdin); raise SystemExit(0 if any(int(c.get("ffmpeg_pid",0)) > 0 for c in d.get("cameras",{}).values()) else 1)' 2>/dev/null; then
    replay_started="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    break
  fi
  sleep 1
done
if [[ -z "$replay_started" ]]; then
  docker compose --profile night-replay logs --tail 80 frigate-night-replay >&2 || true
  docker compose --profile night-replay stop frigate-night-replay >/dev/null 2>&1 || true
  echo "Archive replay did not begin producing frames within 45 seconds" >&2
  exit 4
fi
python3 - "$source_start" "$source_end" "$started" "$replay_started" "$duration" "$replay_duration" "$selection" "$archive_mode" <<'PY'
import json
import pathlib
import sys

manifest = {
    "source_start": sys.argv[1],
    "source_end": sys.argv[2],
    "container_started_at": sys.argv[3],
    "replay_started_at": sys.argv[4],
    "duration_seconds": int(sys.argv[5]),
    "replay_duration_seconds": int(sys.argv[6]),
    "cameras": sys.argv[7].split(","),
    "archive_mode": sys.argv[8],
    "delivery": "nvr-http-download-local-replay",
    "status": "running",
}
pathlib.Path("data/frigate-night-replay/manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
PY

# Frigate's watchdog retries a finite local file after EOF. Stop the isolated
# service just after one pass so the archive cannot wrap and duplicate events.
supervisor_log="$root/data/frigate-night-replay/supervisor.log"
nohup bash -c "sleep $((replay_duration + 5)); cd '$root'; docker compose --profile night-replay stop frigate-night-replay; python3 - <<'PY'
import json, pathlib
p=pathlib.Path('data/frigate-night-replay/manifest.json')
d=json.loads(p.read_text()); d['status']='completed'; p.write_text(json.dumps(d,indent=2)+'\\n')
PY" >"$supervisor_log" 2>&1 </dev/null &
echo "$!" > data/frigate-night-replay/supervisor.pid

echo "Archive replay started for $selection: $source_start -> $source_end"
echo "Retained media replay time: $((replay_duration / 3600))h $(((replay_duration % 3600) / 60))m $((replay_duration % 60))s"
echo "Progress: python3 scripts/report-night-replay.py"
