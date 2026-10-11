#!/usr/bin/env bash
# Generate runtime-only camera service files. Never commit the output.
set -euo pipefail
root="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
cd "$root"

if [[ ! -f .env ]]; then
  echo "Missing .env. Copy .env.example to .env and fill in local values." >&2
  exit 1
fi

set -a
# shellcheck disable=SC1091
source .env
set +a
: "${CCTV_USERNAME:?CCTV_USERNAME is required}"
: "${CCTV_PASSWORD:?CCTV_PASSWORD is required}"
: "${NVR_HOST:?NVR_HOST is required}"

if [[ ! -f config/cameras.json ]]; then
  echo "Missing config/cameras.json. Copy config/cameras.example.json to config/cameras.json and list your cameras." >&2
  exit 1
fi

export CCTV_USERNAME_RTSP="$(python3 -c 'import os, urllib.parse; print(urllib.parse.quote(os.environ["CCTV_USERNAME"], safe=""))')"
export CCTV_PASSWORD_RTSP="$(python3 -c 'import os, urllib.parse; print(urllib.parse.quote(os.environ["CCTV_PASSWORD"], safe=""))')"

mkdir -p config/generated
for service in go2rtc frigate; do
  python3 scripts/camera_config.py render "config/${service}.yaml.template" | envsubst > "config/generated/${service}.yaml"
done
chmod 600 config/generated/*.yaml
# Camera ids and display names for the web app (no addresses or credentials).
python3 scripts/camera_config.py web-labels config/generated/cameras.json
chmod 644 config/generated/cameras.json
echo "Generated ignored runtime configuration in config/generated/."
