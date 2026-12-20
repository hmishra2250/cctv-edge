#!/usr/bin/env bash
# Synthetic-only manual reproduction. Never starts the production stack.
set -euo pipefail
umask 077

if [[ ${1:-} == --help ]]; then
  echo 'FRIGATE_SMOKE_MODEL=/absolute/model.onnx ./run.sh [smoke|openvino]'
  echo 'Optional FRIGATE_SMOKE_ROOT, FRIGATE_SMOKE_SENSOR, FRIGATE_SMOKE_AC.'
  echo 'For smoke, FRIGATE_SMOKE_CAMERAS=1..128, FRIGATE_SMOKE_CORES=0.5|1|2, FRIGATE_SMOKE_SAMPLES=3..45.'
  echo 'FRIGATE_SMOKE_DECODE=vaapi|software (default vaapi). FRIGATE_SMOKE_DETECTOR=GPU|CPU (default GPU).'
  echo 'FRIGATE_SMOKE_THREADS=auto|1|2 for software decode. Applies before the detection input.'
  echo 'FRIGATE_SMOKE_ENCODER=vaapi|software. For desktops use FRIGATE_SMOKE_AC=desktop-mains.'
  echo 'Defaults remain 2 cameras, 0.5 CPU cores, 3 samples. Container inherits CPU affinity.'
  exit 0
fi
mode=${1:-smoke}
[[ $mode == smoke || $mode == openvino ]] || { echo 'Use smoke or openvino' >&2; exit 2; }
for command in python3 docker ffmpeg ffprobe nice flock; do
  command -v "$command" >/dev/null || { echo "Missing existing executable: $command" >&2; exit 2; }
done
: "${FRIGATE_SMOKE_MODEL:?Set the existing YOLOv9-t 320 ONNX model path}"
export FRIGATE_SMOKE_MODEL
FRIGATE_SMOKE_MODEL=$(python3 -c 'import pathlib,sys; print(pathlib.Path(sys.argv[1]).expanduser().resolve())' "$FRIGATE_SMOKE_MODEL")
[[ -f $FRIGATE_SMOKE_MODEL ]] || { echo 'Model file is missing' >&2; exit 2; }
export FRIGATE_SMOKE_ROOT=${FRIGATE_SMOKE_ROOT:-${XDG_CACHE_HOME:-$HOME/.cache}/cctv-edge/frigate-smoke}
export FRIGATE_SMOKE_SENSOR=${FRIGATE_SMOKE_SENSOR:-/sys/class/hwmon/hwmon5/temp1_input}
export FRIGATE_SMOKE_AC=${FRIGATE_SMOKE_AC:-/sys/class/power_supply/ADP1/online}
[[ -r $FRIGATE_SMOKE_SENSOR && ( -r $FRIGATE_SMOKE_AC || $FRIGATE_SMOKE_AC == desktop-mains ) ]] || { echo 'Set readable package-temperature and AC-online paths' >&2; exit 2; }
HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
requires_intel=$(python3 "$HERE/helpers.py" needs-intel "$mode")
if [[ $requires_intel == yes ]]; then
  [[ -r /sys/class/drm/renderD128/device/vendor && $(cat /sys/class/drm/renderD128/device/vendor) == 0x8086 ]] || { echo 'Selected encode/decode/detector mode requires Intel renderD128' >&2; exit 2; }
fi
docker image inspect ghcr.io/blakeblackshear/frigate:0.17.2 >/dev/null
export FRIGATE_SMOKE_CONTAINER="cctv-edge-frigate-smoke-$(python3 -c 'import secrets; print(secrets.token_hex(6))')"

python3 - "$FRIGATE_SMOKE_ROOT" <<'PY'
import pathlib,sys
root=pathlib.Path(sys.argv[1]).expanduser().resolve()
marker=root/'.cctv-edge-frigate-smoke'
if root.exists() and any(root.iterdir()) and not marker.exists():
    raise SystemExit('Use a new dedicated scratch directory')
root.mkdir(parents=True,exist_ok=True)
marker.touch()
PY
FRIGATE_SMOKE_ROOT=$(python3 -c 'import pathlib,sys; print(pathlib.Path(sys.argv[1]).expanduser().resolve())' "$FRIGATE_SMOKE_ROOT")
export FRIGATE_SMOKE_ROOT
exec 9>"$FRIGATE_SMOKE_ROOT/.run.lock"
flock -n 9 || { echo 'Another reproduction owns this scratch directory' >&2; exit 2; }
mkdir -p "$FRIGATE_SMOKE_ROOT/smoke/config" "$FRIGATE_SMOKE_ROOT/smoke/media"
if [[ $mode == smoke ]]; then
  # A stopped rerun must never inherit a successful result from the prior run.
  for file in smoke/results.json smoke/capture.jsonl smoke/frigate.log synthetic-frigate-phase-result.json; do
    rm -f -- "$FRIGATE_SMOKE_ROOT/$file"
  done
  python3 "$HERE/helpers.py" space "$FRIGATE_SMOKE_ROOT" > "$FRIGATE_SMOKE_ROOT/space-budget-bytes"
  python3 "$HERE/helpers.py" prepare "$FRIGATE_SMOKE_ROOT"
else
  cp "$HERE/config.json" "$FRIGATE_SMOKE_ROOT/smoke/config/config.yml"
fi
date +%s > "$FRIGATE_SMOKE_ROOT/last-phase-finished"
echo "Results stay in $FRIGATE_SMOKE_ROOT. Initial and inter-phase rest is at least 120 seconds."
if [[ $mode == smoke ]]; then
  phase_timeout=$(python3 "$HERE/helpers.py" timeout)
  exec python3 -u "$HERE/guard.py" --phase synthetic-frigate --timeout "$phase_timeout" --container "$FRIGATE_SMOKE_CONTAINER" -- nice -n 15 python3 -u "$HERE/driver.py"
fi
exec python3 -u "$HERE/guard.py" --phase standalone-openvino --timeout 150 --container "$FRIGATE_SMOKE_CONTAINER" -- \
  docker run --pull=never --rm --name "$FRIGATE_SMOKE_CONTAINER" --network none --runtime runc \
  --env NVIDIA_VISIBLE_DEVICES=void --env CUDA_VISIBLE_DEVICES= --memory 3g \
  --cpu-period 20000 --cpu-quota 10000 --device /dev/dri/renderD128 --entrypoint python3 \
  --mount "type=bind,src=$HERE,dst=/candidate,readonly" \
  --mount "type=bind,src=$FRIGATE_SMOKE_MODEL,dst=/models/yolov9-t-320.onnx,readonly" \
  ghcr.io/blakeblackshear/frigate:0.17.2 -u /candidate/openvino_probe.py
