#!/usr/bin/env bash
# Generate runtime-only camera service files. Never commit the output.
set -euo pipefail
umask 077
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
# NVR settings are optional for sites that only use generic RTSP cameras.
# camera_config.py checks Dahua credentials when those cameras are present.
if [[ ! -f "${CAMERAS_CONFIG:-config/cameras.json}" ]]; then
  echo "Missing camera configuration. Copy config/cameras.example.json to config/cameras.json and list your cameras." >&2
  exit 1
fi

mkdir -p config/generated
# Stage all outputs before replacing any files, so invalid inputs leave the
# previous working configuration available. Restrictive permissions apply at
# creation time because the rendered YAML contains camera credentials.
staging="$(mktemp -d config/generated/.prepare.XXXXXX)"
trap 'rm -rf -- "$staging"' EXIT
for service in go2rtc frigate; do
  python3 scripts/camera_config.py render "config/${service}.yaml.template" > "$staging/${service}.yaml"
done
python3 scripts/camera_config.py web-labels "$staging/cameras.json"
chmod 644 "$staging/cameras.json"
for filename in go2rtc.yaml frigate.yaml cameras.json; do
  mv -- "$staging/$filename" "config/generated/$filename"
done
echo "Generated ignored runtime configuration in config/generated/."
