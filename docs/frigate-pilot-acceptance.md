# Check a Frigate pilot capture

Use `scripts/check_frigate_capture.py` to assess exported Frigate statistics against the camera list and detection FPS configured for an installation. It runs offline with Python 3 and the standard library. It opens the capture file and prints a JSON report. It makes no network requests and needs no credentials.

## Collect a private sample

Once the site has settled, run this on its Docker host. Replace the container name and feed names with the surveyed inventory. Use a fresh output filename for each session.

```sh
umask 077
docker exec -i frigate python3 - front gate < scripts/capture_frigate_stats.py > pilot-stats.jsonl
```

The collector runs inside the existing container against its loopback stats endpoint on port 5000. It opens no ports, follows no redirects and writes only the specified camera counters, anonymized detector timings and timestamps. The default 12 samples at 30-second intervals cover about 330 seconds. For a two-hour test add `--samples 241` after the camera names. A failed read exits with code 2 and marks the file incomplete. Keep camera names and sample files private. Stage motion on each feed to check detector activity, then repeat under night lighting and ordinary peak traffic.

## Capture format

Export one `/api/stats` response per line with its timezone-aware collection time. Each JSONL line has this shape, abbreviated here to one camera.

```json
{"captured_at":"2026-12-19T12:00:00+00:00","stats":{"cameras":{"front":{"camera_fps":3.0,"process_fps":3.0,"skipped_fps":0.0,"detection_fps":0.8}},"detectors":{"ov":{"inference_speed":8.4}}}}
```

Include every camera's metrics from each response. Collect after startup has settled, with timestamps in collection order. Keep the original capture locally for review. The report includes only requested camera names, numeric summaries and sample indices. It excludes other stats fields and raw payloads. Use the configured Frigate detection FPS for each target, such as 3 or 5, rather than the main recording stream's FPS.

## Run the check

From the repository root, run the following against a local capture.

```sh
python3 scripts/check_frigate_capture.py pilot-stats.jsonl \
  --camera front=3 --camera gate=3 --require-detector > pilot-acceptance.json
```

Repeat `--camera` for every expected feed. Supply the inventory explicitly so a missing camera can be detected. Targets can differ between cameras. Extra cameras in the capture are ignored, so this check covers only the listed inventory.

The default policy requires at least 12 samples spanning at least 300 seconds, with no gap above 60 seconds. Capture every 30 seconds for at least 330 seconds to obtain 12 samples. In every sample, both `camera_fps` and `process_fps` must reach 90% of the camera's target, and `skipped_fps` must equal zero. Override the policy with `--min-samples`, `--min-seconds`, `--max-gap`, `--min-ratio` or `--max-skipped-fps` when the pilot has explicit different acceptance criteria. The report records all thresholds used.

The process returns one of three exit codes.

| Exit | Status | Meaning |
| --- | --- | --- |
| 0 | `pass` | All listed feeds satisfy the policy throughout a sufficient capture. |
| 1 | `fail` | An expected feed is missing or a valid sampled metric breaches its threshold. |
| 2 | `insufficient_evidence` | The capture is too short, has large gaps, invalid metrics or timestamps, lacks required detector activity, or cannot be read. |

Observed failures take precedence when the capture also lacks evidence. Sample indices are one-based data-line indices, excluding blank lines. Duplicate or reversed timestamps prevent a pass. Missing, negative, boolean, nonnumeric or nonfinite metric values cannot count as zero.

## Exercise the detector separately

During a controlled motion test, use `--require-detector`. Every listed camera must have at least one sample with positive `detection_fps` and a detector with a positive `inference_speed` in the same snapshot. A quiet scene may produce zero detection requests. Without this flag, the camera throughput check can pass with `detector_activity` reported as `unobserved`.

A positive inference timing may be a cached value. This test establishes sampled requests alongside a reported detector timing. It does not prove accurate object recognition, attribute a particular inference to a camera, or measure detector latency distributions. Review real events and labels separately.

## Reproduce the fixtures

The fixtures are invented statistics for CLI regression tests. They contain no real camera capture.

```sh
python3 scripts/check_frigate_capture.py scripts/fixtures/frigate-capture/pass.jsonl --camera front=3 --camera gate=3 --require-detector
python3 scripts/check_frigate_capture.py scripts/fixtures/frigate-capture/fail.jsonl --camera front=3 --camera gate=3
python3 scripts/check_frigate_capture.py scripts/fixtures/frigate-capture/incomplete.jsonl --camera front=3 --camera gate=3
python3 -m unittest discover -s scripts -p test_check_frigate_capture.py
```

These commands return 0, 1, 2 and 0 respectively. No real deployment acceptance is claimed by these fixtures.

## Scope of a passing result

The check measures sampled Frigate processing and skipped-frame rates over the supplied window. `skipped_fps` is a rate reported by Frigate, so the report provides neither an exact dropped-frame count nor evidence about frames between samples. It does not verify video content, freeze detection, recordings, retention, playback, detection accuracy, power recovery, temperatures or network reachability. A five-minute capture is an initial throughput check. Choose a longer duration for sustained capacity and repeat during daylight, night and expected motion load before accepting an installation. Site-specific evidence is still needed for any mini PC or camera count.
