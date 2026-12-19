# Isolated Frigate reproduction

This manual harness preserves the synthetic mixed H.264/HEVC VAAPI test and standalone OpenVINO probe used during pipeline validation. It needs an Intel GPU at `renderD128`, existing Docker/FFmpeg tools, the already downloaded official Frigate 0.17.2 image, and the YOLOv9-t 320 ONNX artifact from `scripts/prepare-model.sh`. It performs no downloads and changes no production configuration or services.

Run on an idle Linux host after other compute jobs finish. Select the package-temperature sensor and AC-online file for that host. `temp1_input` must contain millidegrees Celsius and the AC file must contain `1` when connected.

```bash
export FRIGATE_SMOKE_MODEL=/absolute/path/to/yolov9-t-320.onnx
export FRIGATE_SMOKE_ROOT="$HOME/.cache/cctv-edge/frigate-smoke"
export FRIGATE_SMOKE_SENSOR=/sys/class/hwmon/hwmon5/temp1_input
export FRIGATE_SMOKE_AC=/sys/class/power_supply/ADP1/online
./scripts/frigate-smoke/run.sh smoke
./scripts/frigate-smoke/run.sh openvino
```

Use a fresh dedicated scratch directory. Later runs may reuse a directory carrying this harness's marker. The scripts overwrite their own synthetic fixtures, test configuration, result files and logs there. A lock prevents two runs from using the same scratch directory concurrently.

Each command waits at least 120 seconds on its first run and between phases, requires AC and CPU below 78°C for 30 seconds, samples every three seconds, and stops its own process/container at 90°C or AC loss. Containers default to a 0.5 CPU quota, 3 GiB memory limit, Intel device access, networking disabled and no published ports. NVIDIA visibility is disabled and the standard runtime is explicit. Test containers are removed on completion. The scratch directory retains synthetic media and evidence.

`smoke` creates a 1080p main fixture plus H.264 and HEVC 640×360 motion fixtures. Each camera selects VAAPI while the global QSV default remains in `config.json`. The fixture has a five-second black baseline followed by a moving 32×32 white box. It samples capture, processing, skipped and detector FPS three times by default, creates a manual five-second `person` event, retrieves its clip, and probes for H.264 1920×1080 video. Test-only continuous retention is enabled to ensure a source recording. The default product retention policy is unchanged.

The observed smoke run exits **1** because detector throughput stayed zero and processing stalled. Manual event creation and 1080p playback passed. This is the reproduction target. Exit 0 requires both cameras to process frames and submit detector requests, plus the valid main-resolution clip. The 10 ms startup `inference_speed` value alone is insufficient to pass. The script stores `smoke/results.json`, `smoke/frigate.log`, phase results and temperature samples.

`openvino` isolates the same model on GPU.0, logs import/read/compile stages, and requires three finite-output inferences on zero input. This probe passed in the observed environment. It does not certify Frigate's detector queue, real-camera accuracy or multi-camera capacity.

## Longer two-core check

On Ubunex the packaged script [passed all ten checks](../../docs/frigate-two-camera.json) with the following settings after the half-core trial stalled. The smoke container inherits the launcher's CPU affinity. Verify the processor topology before using this specific CPU list elsewhere.

```bash
FRIGATE_SMOKE_CORES=2 FRIGATE_SMOKE_SAMPLES=10 \
  taskset -c 18-23 bash scripts/frigate-smoke/run.sh smoke
```

Select a CPU quota of 0.5, 1 or 2 and 3 to 10 polls. The steady-state checks require at least 2.8 processed fps and zero skipped fps on each of the last three polls and positive detector throughput on each camera at least once in those three. The isolated OpenVINO probe uses a fixed half-core quota. The [interpretation](../../docs/streams.md#two-core-retest-with-detector-activity) separates startup skips, throughput and recognition quality.
