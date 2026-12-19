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

`smoke` creates a 1080p main fixture plus H.264 and HEVC 640×360 motion fixtures. Each camera defaults to VAAPI. Set `FRIGATE_SMOKE_DECODE=software` to clear both global and per-camera hardware decode flags. Fixture encoding and OpenVINO inference still use Intel graphics. The fixture has a five-second black baseline followed by a moving 32×32 white box. It samples capture, processing, skipped and detector FPS three times by default, creates a manual five-second `person` event per camera and retrieves each clip. The checker verifies camera identity, HTTP status, byte count, codec, dimensions and decoded frames in the first eight packets. The two-camera HEVC fixture records its 360p substream. All other archives use 1080p H.264. Test-only continuous retention is enabled to ensure a source recording. The default product retention policy is unchanged.

The original half-core smoke run exited **1** because detector throughput stayed zero and processing stalled. Manual event creation and 1080p playback passed. This is the reproduction target. Exit 0 now requires all cameras to process frames and submit detector requests, the requested decoder to be active, all archive checks to pass and the bounded container log to be available without FFmpeg crashes, read failures or surface sync failures. Keep raw logs private. The 10 ms startup `inference_speed` value alone is insufficient to pass. The script stores `smoke/results.json`, `smoke/frigate.log`, phase results and temperature samples.

`openvino` isolates the same model on GPU.0, logs import/read/compile stages, and requires three finite-output inferences on zero input. This probe passed in the observed environment. It does not certify Frigate's detector queue, real-camera accuracy or multi-camera capacity.

## Longer two-core check

On Ubunex the earlier version [passed all ten checks](../../docs/frigate-two-camera.json) with the following settings after the half-core trial stalled. The smoke container inherits the launcher's CPU affinity. Verify the processor topology before using this specific CPU list elsewhere.

```bash
FRIGATE_SMOKE_CORES=2 FRIGATE_SMOKE_SAMPLES=10 \
  taskset -c 18-23 bash scripts/frigate-smoke/run.sh smoke
```

Select a CPU quota of 0.5, 1 or 2 and 3 to 45 polls, with eight seconds between polls. The steady-state checks require valid counters, at least 2.8 source and processed fps and zero skipped fps on each of the last three polls and positive detector throughput on each camera at least once in those three, coinciding with a positive detector timing. The isolated OpenVINO probe uses a fixed half-core quota. The [interpretation](../../docs/streams.md#two-core-retest-with-detector-activity) separates startup skips, throughput and recognition quality.

## Opt-in five-camera stress fixture

The default invocation above retains the original two-camera configuration and fixtures. Set `FRIGATE_SMOKE_CAMERAS=5` to generate five independent detection fixtures: three H.264 and two HEVC streams at 640×360, each with a different moving-box trajectory. Every camera gets a distinct `streams/<camera>/detect.mp4` input and a separate `streams/<camera>/main.mp4` 1080p H.264 record input. The main files contain copies of the same synthetic scene. Frigate separates recording archives by camera ID; detection and recording roles do not share an input in this mode.

```bash
FRIGATE_SMOKE_DECODE=software FRIGATE_SMOKE_CAMERAS=5 FRIGATE_SMOKE_CORES=2 FRIGATE_SMOKE_SAMPLES=45 \
  taskset -c 18-23 bash scripts/frigate-smoke/run.sh smoke
```

Use a separate scratch directory and change `software` to `vaapi` to compare accelerated decoding. Only counts 2 and 5 are accepted. All device, memory, CPU, network, AC and temperature limits remain enforced. The guarded phase budget grows from 240 seconds to at most 700 seconds for five cameras and 45 polls, including fixture generation, startup and the manual event check. See [Ubunex measurements](../../docs/streams.md#five-camera-decoder-trials). Synthetic fixtures do not establish deployment capacity or recognition quality.

Each run also writes `smoke/capture.jsonl`: timezone-aware timestamps, the four FPS counters for every selected camera, and anonymous detector inference timings. It excludes other raw API fields and retains startup samples. Forty-five polls eight seconds apart span at least 352 seconds. Review the complete capture with the existing offline checker:

```bash
python3 scripts/check_frigate_capture.py "$FRIGATE_SMOKE_ROOT/smoke/capture.jsonl" \
  --camera synthetic=3 --camera synthetic_hevc=3 \
  --camera synthetic_3=3 --camera synthetic_4=3 --camera synthetic_5=3 \
  --require-detector
```

The checker applies its thresholds to every captured sample, so startup skips or stalls can fail this review even when the harness's last-three-poll checks pass. Missing/invalid counters and unobserved detector activity cannot produce a pass. A caught sampling error appends an invalid-envelope marker so partial evidence is rejected. Always inspect the guard's phase result and `results.json` alongside JSONL: forced termination can leave an otherwise parseable partial capture. The first VAAPI trial checked the primary archive only. Current runs check all archives, sampling the beginning of each clip. They do not verify end-to-end continuity or that the contents differ. The white box creates motion and detector requests, but is not a recognition accuracy fixture.

To reproduce both reported windows from either committed JSONL file, run the same checker on the original file and then a copy starting at poll six. Keep the full result even if it fails.

```bash
capture=docs/benchmarks/five-software.jsonl
targets=(--camera synthetic=3 --camera synthetic_hevc=3 --camera synthetic_3=3 --camera synthetic_4=3 --camera synthetic_5=3 --require-detector)
python3 scripts/check_frigate_capture.py "$capture" "${targets[@]}"
window=$(mktemp)
tail -n +6 "$capture" > "$window"
python3 scripts/check_frigate_capture.py "$window" "${targets[@]}"
rm -- "$window"
```
