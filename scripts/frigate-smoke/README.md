# Isolated Frigate reproduction

This manual harness preserves the synthetic mixed H.264/HEVC VAAPI test and standalone OpenVINO probe used during pipeline validation. The default VAAPI/GPU profile needs an Intel GPU at `renderD128`. All profiles need existing Docker/FFmpeg tools, the already downloaded official Frigate 0.17.2 image, and the YOLOv9-t 320 ONNX artifact from `scripts/prepare-model.sh`. It performs no downloads and changes no production configuration or services.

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

`smoke` creates a 1080p main fixture plus H.264 and HEVC 640×360 motion fixtures. Each camera defaults to VAAPI. Set `FRIGATE_SMOKE_DECODE=software` to clear both global and per-camera hardware decode flags. Fixture encoding defaults to Intel graphics independently of the decoder. Use the complete CPU profile below for a machine without a render node. The fixture has a five-second black baseline followed by a moving 32×32 white box. It samples capture, processing, skipped and detector FPS three times by default, creates a manual five-second `person` event per camera and retrieves each clip. The checker verifies camera identity, HTTP status, byte count, codec, dimensions and decoded frames in the first eight packets. The two-camera HEVC fixture records its 360p substream. All other archives use 1080p H.264. Test-only continuous retention is enabled to ensure a source recording. The default product retention policy is unchanged.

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

Use a separate scratch directory and change `software` to `vaapi` to compare accelerated decoding. Camera counts from 1 to 128 are accepted. The original two-camera profile retains its historical recording layout. Other counts use independent detection inputs and a separate 1080p record input for every camera. All device, memory, CPU, network, AC and temperature limits remain enforced. The guarded phase budget grows from 240 seconds to at most 700 seconds for five cameras and 45 polls, including fixture generation, startup and the manual event check. See [Ubunex measurements](../../docs/streams.md#five-camera-decoder-trials). Synthetic fixtures do not establish deployment capacity or recognition quality.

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

## CPU-only and desktop machines

Set all three processing choices for a machine without Intel graphics. The software encoder needs FFmpeg builds containing `libx264` and `libx265`. It generates H.264 and HEVC fixtures with one encoder thread and disables x265 worker pools. The model still runs through OpenVINO CPU inside the existing Frigate image.

```bash
export FRIGATE_SMOKE_ENCODER=software
export FRIGATE_SMOKE_DECODE=software
export FRIGATE_SMOKE_DETECTOR=CPU
export FRIGATE_SMOKE_ROOT="$HOME/.cache/cctv-edge/frigate-smoke-cpu"
export FRIGATE_SMOKE_SENSOR=/sys/class/hwmon/hwmon0/temp1_input
# For a desktop continuously supplied by mains power with no AC-online sensor.
export FRIGATE_SMOKE_AC=desktop-mains
FRIGATE_SMOKE_CAMERAS=4 FRIGATE_SMOKE_CORES=2 FRIGATE_SMOKE_SAMPLES=45 \
  bash scripts/frigate-smoke/run.sh smoke
```

Verify the temperature path on the actual machine before running. `desktop-mains` explicitly acknowledges mains power without sensing it. Phase evidence and temperature samples carry `power_verified=false` in that mode. On laptops continue supplying a real AC-online file so power loss stops the test. Temperature monitoring and the 90°C stop remain required. `openvino` continues to be the standalone Intel GPU probe regardless of these software settings.

To compare CPU inference with Intel inference on the same box, keep the decoder, encoder, camera count, CPU quota and sample count fixed and change only `FRIGATE_SMOKE_DETECTOR=GPU`. Give each variant its own scratch directory and preserve both reports. Fixture encoding mode is recorded in `smoke/results.json`. Software encoding adds 120 seconds to the guarded phase budget. No inference on a CPU-only appliance has been established by these configuration checks.

## Increasing the camera count

`FRIGATE_SMOKE_CAMERAS` accepts any integer from 1 to 128. Start with one camera, establish a passing baseline, then increase through the proposed customer's count. Counts above two alternate H.264 and HEVC detection fixtures and produce independent moving-box trajectories. One camera uses H.264 only. The fixed 3 GiB container memory cap and CPU quotas of 0.5, 1 or 2 cores remain in effect. A high camera count may fail these limits. Such a failure provides evidence about this bounded test profile and does not determine a machine's capacity under another allocation.

Before fixture generation, the harness estimates scratch space using an 8 Mbit/s aggregate allowance per camera over the phase time budget, plus fixture time and 2 GiB reserve. It saves the allowance in `space-budget-bytes` and refuses a run when free space is insufficient. This is a conservative synthetic-test allowance, separate from the production storage calculator. Encoded bitrate can differ, so the guard also stops its own process/container if scratch free space falls below 256 MiB. Keep the scratch directory on a dedicated test disk when generating large workloads. The harness retains recordings after the run. Inspect and remove only your own marked test directory when its evidence is no longer needed.

For arbitrary counts, generate the complete offline review arguments from the camera count saved in the run. Run from the repository root with `FRIGATE_SMOKE_ROOT` set to the tested scratch directory.

```bash
python3 - <<'PYTHON'
import importlib.util, json, os, subprocess, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location('smoke_helpers', 'scripts/frigate-smoke/helpers.py')
helpers = importlib.util.module_from_spec(spec)
spec.loader.exec_module(helpers)
root = Path(os.environ['FRIGATE_SMOKE_ROOT'])
count = json.loads((root / 'smoke/results.json').read_text())['camera_count']
targets = [argument for camera in helpers.camera_specs(count)
           for argument in ('--camera', camera['id'] + '=3')]
subprocess.run([sys.executable, 'scripts/check_frigate_capture.py',
                str(root / 'smoke/capture.jsonl'),
                *targets, '--require-detector'], check=True)
PYTHON
```

Preserve the full JSONL including startup, the phase result and `smoke/results.json`. Check the guard exit and every exported recording. This synthetic motion fixture verifies processing, decoder operation and archive access. Customer detection tuning additionally needs labeled day/night footage, simultaneous incidents, network reconnections and complete recording continuity checks on the actual appliance.

Offline regression checks can run without Docker, a render node or the model.

```bash
python3 -m unittest discover -s scripts/frigate-smoke -p 'test_*.py'
python3 -m unittest discover -s tests -p test_frigate_smoke.py
bash -n scripts/frigate-smoke/run.sh
```

## Test decoder contention

Keep camera inputs, model, output FPS, limits and recording settings fixed. Use a different scratch root per attempt. Under software decode compare the default `FRIGATE_SMOKE_THREADS=auto` with `1` or `2`. The override places FFmpeg's input thread option before the detection input and leaves separate recording inputs alone. The smoke driver checks the running decoder arguments in the isolated container. It records only the mode and thread count. The option does not constrain the detector runtime or change the encoded recording stream.

Try 45 polls to obtain more than five minutes of counters. Compare all samples including startup, then inspect the steady interval separately. Check the [eight-camera reference runs](../../docs/appliance.md#eight-feeds-on-the-same-laptop). Reproduce using `FRIGATE_SMOKE_CAMERAS=8`, `FRIGATE_SMOKE_CORES=2`, `FRIGATE_SMOKE_SAMPLES=15`, `FRIGATE_SMOKE_ENCODER=software`, `FRIGATE_SMOKE_DECODE=software` and `FRIGATE_SMOKE_DETECTOR=CPU` or `GPU`.
