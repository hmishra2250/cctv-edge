# Test a proposed appliance on the actual machine

Use `scripts/qualify_appliance.py` to combine the existing replay, Frigate stats and decoded recording checks. Run the baseline and the candidate on the physical box being evaluated. A laptop limited to two CPU cores gives useful comparisons, but it cannot certify an N150, Raspberry Pi or NPU appliance. Inventory, codec support, memory bandwidth, drivers, cooling and disks differ.

A report can pass for its supplied replay, fail an observed condition, or return insufficient evidence. Exit codes are 0, 1 and 2 respectively. It always leaves `customer_release_ready` false because this bounded test cannot establish complete field reliability. The report includes SHA256 digests of evidence and configuration files so later comparisons can identify changed inputs. Inventory and event exports are operator-supplied evidence, without independent attestation of their origin.

## Start on the target Linux machine

From the CCTV repository root, generate the three paired trials in a new private directory. Supply the actual Frigate camera IDs. For an isolated fixture, replace `--cameras front gate` with e.g. `--count 8` only if its streams use `cam_1` through `cam_8`. Change the description and target for each hardware configuration.

```sh
python3 scripts/prepare_appliance_trials.py --out trial \
  --machine 'N150 pilot A, 16 GB, 512 GB SSD' --accelerator GPU --fps 3 --cameras front gate
```

The [setup command](../scripts/prepare_appliance_trials.py) reads Linux inventory and creates three manifests without contacting cameras, starting Frigate, running inference or overwriting an existing directory. Use a new output directory for each comparison. Keep bundles private. Supply these files in the generated layout.

| Directory | Contents to add |
|---|---|
| `trial/` | Shared `baseline.yml`, `candidate.yml` with secrets removed, `labels.json`, one `<id>-source.mp4` per camera |
| Each of `trial/trial-1/` through `trial/trial-3/` | Independent `baseline.jsonl`, `candidate.jsonl`, `baseline-events.json`, `candidate-events.json`, `temperatures.jsonl` and each candidate's `<id>-recording.mp4` |

Follow the capture instructions below, using the pair directory for output paths. For mixed detection rates, edit the `cameras` mapping identically in all three manifests. After replay, from the repository root run

```sh
python3 scripts/qualify_appliance.py trial/trial-1/trial.json --output trial/trial-1/report.json
python3 scripts/compare_appliance_trials.py trial/trial-*/trial.json --output trial/comparison.json
```

On Ubunex, generating three 128-channel manifests passed the inventory check and produced `insufficient_evidence` until supplied with actual replay data. This exercises setup only. The following sections also show how to build a single standalone pair by hand.

## Prepare a repeatable trial

1. Start with the [appliance pilot](appliance.md) and [isolated stream fixture](streams.md). Use a dedicated test network and scratch recording directory. Record the exact machine, firmware, OS, driver, container image digest, model SHA256, detector backend, decoding preset, detection resolution and FPS, recording codec, bitrate and camera firmware. Save baseline and candidate configuration files with credentials removed.
2. Select representative source clips with small distant people, fast crossings, darkness, rain, headlights, crowding and quiet periods. Keep the full-resolution sources. Manually label incident intervals on a common replay clock using the schema in [event acceptance](acceptance.md). Include labelled incidents for every camera. Export baseline and candidate events in the same schema and clock.
3. Replay identical clips, camera count, time offsets and simultaneous motion for each configuration. Change one setting per comparison. Begin with software decode and CPU detection, then compare supported hardware decode, then supported GPU or NPU inference. Repeat each combination at least three times after cooldown. Retain each report, including startup and failed runs.
4. Export an aligned source interval and recorded interval per camera, with the same first and last video frames. The verifier decodes both, checks pixels, order and relative timing, and rejects truncated evidence. Use short intervals of at most 1,800 frames by default or up to 3,600 with `--max-frames`. Split a longer archive into aligned intervals and check all intervals separately. An isolated matched clip cannot prove that the surrounding archive has no gaps.

On the candidate Linux host, collect its inventory in the same environment used for deployment. Runtime discovery is optional and can wake accelerators.

```sh
mkdir -p trial
python3 scripts/hardware_probe.py --runtime > trial/hardware.json
```

Use the existing stats collector inside the relevant Frigate container. The example assumes a disposable container named `frigate-trial` and two camera names `front` and `gate`. Substitute the actual names. Copying this script does not require restarting the container.

```sh
docker cp scripts/capture_frigate_stats.py frigate-trial:/tmp/capture_frigate_stats.py
docker exec frigate-trial python3 /tmp/capture_frigate_stats.py \
  front gate --samples 12 --interval 30 > trial/baseline.jsonl
```

Repeat into `trial/candidate.jsonl` during the candidate run. Each capture must span at least 300 seconds, contain at least 12 strictly ordered samples, and have no sample gap above 60 seconds. The checker requires each named camera to sustain its declared detection target in `camera_fps` and `process_fps`, sampled `skipped_fps` to stay zero, and detector activity to occur. These are sampled processing counters. They do not independently measure original camera capture quality or total lost frames.

## Capture temperatures during the candidate run

Select sensors by their documented label and physical device. Inspect Linux hwmon labels and paths, then set `CPU_TEMP_PATH` to the CPU package sensor file. For GPU inference also set `GPU_TEMP_PATH` to a verified GPU temperature file. The example expects hwmon millidegrees Celsius. A system with another sensor interface needs an equivalent collector producing the same JSONL fields. If GPU temperature evidence is unavailable, the combined report stays incomplete.

Run this collector just before the candidate stats capture, in a separate terminal, so its first sample precedes that capture and its last sample follows it.

```sh
python3 - <<'PY' > trial/temperatures.jsonl
import datetime, json, os, pathlib, time
cpu = pathlib.Path(os.environ['CPU_TEMP_PATH'])
gpu = pathlib.Path(os.environ['GPU_TEMP_PATH']) if os.environ.get('GPU_TEMP_PATH') else None
for index in range(13):
    if index:
        time.sleep(30)
    row = {'captured_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
           'cpu_c': float(cpu.read_text()) / 1000}
    if gpu:
        row['gpu_c'] = float(gpu.read_text()) / 1000
    print(json.dumps(row), flush=True)
PY
```

Use the machine's own monitoring and stop/cooldown control during a trial. The qualification command reads completed files and does not stop workloads. Its default acceptance limits are 85°C CPU and 80°C GPU, recorded in the report. Adjust `max_cpu_c` and `max_gpu_c` for the selected device and operating policy. NPU trials currently check CPU temperatures and require separate review of NPU throttling and thermal telemetry.

## Build and evaluate the evidence bundle

Save the following as `trial/trial.json`. Paths are relative to that manifest. Put the actual clips, event exports and configurations alongside it. Use descriptive machine details and one `cameras` and `recordings` entry for every channel, whether there is one camera or 128. Keep all baseline and candidate events on the same clock as the labels.

```json
{
  "schema_version": 1,
  "machine": "N150 test unit, 16 GB RAM, exact SSD and OS recorded in trial notes",
  "accelerator": "CPU",
  "cameras": {"front": 3, "gate": 3},
  "hardware": "hardware.json",
  "max_cpu_c": 85,
  "max_gpu_c": 80,
  "temperatures": "temperatures.jsonl",
  "labels": "labels.json",
  "baseline": {
    "config": "baseline.yml",
    "stats": "baseline.jsonl",
    "events": "baseline-events.json"
  },
  "candidate": {
    "config": "candidate.yml",
    "stats": "candidate.jsonl",
    "events": "candidate-events.json"
  },
  "recordings": {
    "front": {"source": "front-source.mp4", "recording": "front-recording.mp4"},
    "gate": {"source": "gate-source.mp4", "recording": "gate-recording.mp4"}
  }
}
```

```sh
python3 scripts/qualify_appliance.py trial/trial.json --output trial/report.json
```

A pass requires valid Linux CPU and memory inventory, both processing captures to pass, temperature coverage of the candidate capture, all labelled candidate incidents matched at temporal IoU ≥0.5, no newly missed incident or increased unmatched prediction count, and complete matching video frames for every supplied camera interval. An incident missed by both configurations still fails this acceptance replay. The report shows median detector time and its baseline-to-candidate ratio. That ratio measures detector speed only, and does not establish whole-system efficiency or a supported camera count. Manually review the chronological incident matching and duplicate alerts in source footage.

## Decide whether a faster detector is repeatable

For three independent pairs, preserve each original manifest and its evidence. Capture baseline and candidate one at a time on the same box. Alternate their order between pairs to reduce warm-cache and temperature bias. Reuse a fixed hardware inventory from the start of the trial, the same labelled source files, camera IDs, target rates and acceptance policy. Save the two different redacted detector configurations once. Use at least 12 active detector polls in each capture. Include quiet periods separately and extend the capture if needed.

```sh
python3 scripts/compare_appliance_trials.py \
  trial-1/trial.json trial-2/trial.json trial-3/trial.json \
  --min-gain 5 --output comparison.json
```

The command rechecks the original videos and incidents. Every pair must qualify. It rejects overlapping capture intervals, changed input hashes and multiple pooled detectors. For each run it takes the median and nearest-rank p95 of the single detector’s reported inference times at active polls. The default decision requires improvement in every pair, at least 5% median reduction across the paired reductions, and no p95 regression in any pair. The 5% cutoff is a configurable screening rule. Polls measure Frigate's reported detector timing. Use a separate event-to-phone trace for alert latency. Missing evidence exits 2, a failed condition exits 1 and the bounded comparison passes with exit 0.

## Determine a sellable camera count

Increase streams and simultaneous activity on the actual appliance while continuous recording, live viewing, incident export and alert delivery operate together. Use common market sizes as convenient trial points, then test the customer's actual count and codec mix. Test beyond the intended count to locate the failure boundary. Preserve margin for startup, simultaneous motion and export instead of deriving capacity from reciprocal detector latency.

Collect a sustained site trial covering day and night, the hottest expected operating conditions, camera disconnect/reconnect, recorder restart, power recovery, disk rollover and full-disk behavior. Measure RAM and swap, queue delay, CPU and accelerator use, wall power, storage growth and end-to-end alert latency. Check continuous archive time coverage with [recording audits](verify-recording.md) and inspect audio independently. Keep the NVR recording even when analytics fails. Record the tested limit with its exact hardware, camera resolutions, bitrate, detector, FPS, retention policy and software revision.

The current Ubunex synthetic fixture and model benchmarks provide development evidence. Physical N150, Raspberry Pi, separate NPU and customer-site qualification remain separate measurements until those devices and scenes have actually been exercised.
