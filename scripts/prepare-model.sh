#!/usr/bin/env bash
# Build the pinned YOLOv9-tiny ONNX detector that Frigate uses.
#
# The Dockerfile below is adapted from the YOLOv9 export recipe in Frigate's
# documentation (https://docs.frigate.video/configuration/object_detectors,
# MIT licensed); the only change is a pinned YOLOv9 commit.
#
# YOLOv9 (https://github.com/WongKinYiu/yolov9) and its weights are GPL-3.0.
# This script downloads them at build time and writes the model to the
# git-ignored data/frigate/model_cache/. The resulting .onnx file is a GPL-3.0
# derivative: never commit it or ship it with this project.
set -euo pipefail

root="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
output="$root/data/frigate/model_cache"
model="$output/yolov9-t-320.onnx"
expected_sha256="97997edea2691c7781ebeed1f485b82f0deb06a50492adb89364e94f116eeb74"

if [[ -f "$model" ]] && [[ "$(sha256sum "$model" | cut -d' ' -f1)" == "$expected_sha256" ]]; then
  echo "YOLOv9 detector is ready: $model"
  exit 0
fi

mkdir -p "$output"
docker build "$root" \
  --build-arg MODEL_SIZE=t \
  --build-arg IMG_SIZE=320 \
  --output "type=local,dest=$output" \
  -f- <<'EOF'
FROM python:3.11 AS build
RUN apt-get update && apt-get install --no-install-recommends -y cmake libgl1 && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.10.4 /uv /bin/
WORKDIR /yolov9
ADD https://github.com/WongKinYiu/yolov9.git#5b1ea9a8b3f0ffe4fe0e203ec6232d788bb3fcff .
RUN uv pip install --system -r requirements.txt
RUN uv pip install --system onnx==1.18.0 onnxruntime onnx-simplifier==0.4.* onnxscript
ARG MODEL_SIZE
ARG IMG_SIZE
ADD https://github.com/WongKinYiu/yolov9/releases/download/v0.1/yolov9-${MODEL_SIZE}-converted.pt yolov9-${MODEL_SIZE}.pt
RUN sed -i "s/ckpt = torch.load(attempt_download(w), map_location='cpu')/ckpt = torch.load(attempt_download(w), map_location='cpu', weights_only=False)/g" models/experimental.py
RUN python3 export.py --weights ./yolov9-${MODEL_SIZE}.pt --imgsz ${IMG_SIZE} --simplify --include onnx
FROM scratch
ARG MODEL_SIZE
ARG IMG_SIZE
COPY --from=build /yolov9/yolov9-${MODEL_SIZE}.onnx /yolov9-${MODEL_SIZE}-${IMG_SIZE}.onnx
EOF

actual_sha256="$(sha256sum "$model" | cut -d' ' -f1)"
if [[ "$actual_sha256" != "$expected_sha256" ]]; then
  echo "Unexpected model checksum: $actual_sha256" >&2
  exit 1
fi
echo "YOLOv9 detector is ready: $model"
