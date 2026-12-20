# Camera streams and small edge computers

The generator accepts mixed RTSP cameras and preserves the existing Dahua fields. Camera IDs and positive, unique `channel` numbers remain required. For a generic camera, `channel` is the local UI slot. It does not add an NVR archive API to that camera. Archive playback and backfill continue to require a Dahua-compatible recorder.

Existing entries with `host` retain main-stream detection and shared `CCTV_USERNAME` / `CCTV_PASSWORD`. To read multiple channels through one Dahua recorder, set each entry's `host` to the recorder address and `rtsp_channel` to its source channel. `rtsp_channel` defaults to 1 for direct camera connections.

## Select a detection stream

Set `detect_stream` to `low` to decode the substream for detection. Frigate retains main-stream packets for event recordings, preserving clip resolution. Frigate snapshots use the detection stream, so snapshot detail decreases with the substream resolution. Omit `detect_stream` or set it to `high` to retain the previous behavior.

`video_codec` describes the detection stream and selects `preset-intel-qsv-h264` or `preset-intel-qsv-h265`. Its default is `h265`. Per-camera `hwaccel` defaults to `qsv`. Set it to `vaapi` to use `preset-vaapi` on a camera whose QSV path fails. This overrides only that camera, leaving the site default and other cameras unchanged. VAAPI selects the decoder from the stream and can handle H.264 and H.265 where the Intel GPU and driver support those codecs. The pipeline still requires an Intel GPU and the configured OpenVINO detector. Generic RTSP support does not add support for other GPU families.

For unstable low-resolution streams set `"hwaccel": "software"` and `"detect_stream": "low"` on the affected camera. This writes `hwaccel_args: []` for that camera. FFmpeg decodes the detection stream on CPU, the main recording remains packet-copied, and the OpenVINO detector stays on the Intel GPU. Verify CPU capacity under motion. The five-camera comparison used software decode on **all five** inputs. Selective fallback on just the HEVC streams needs its own trial.

A Dahua camera can use a H.264 substream while keeping its H.265 main stream.

```json
{
  "id": "entrance",
  "name": "Entrance",
  "channel": 1,
  "host": "192.0.2.11",
  "detect_stream": "low",
  "video_codec": "h264"
}
```

Use a substream whose native size is close to the detector input, commonly 640×360, at 5 fps or more. The default detector processes 3 fps. Match `frigate.detect.width` and `height` to the stream's aspect ratio. Lowering source resolution and frame rate reduces video decoding work. It can also reduce detection of distant people, small objects and fast movement. Compare representative day, night and moving-object clips before changing a site's accepted configuration. Keep main-stream detection on cameras where the substream loses necessary detail.

## Generic RTSP cameras

Use `rtsp_main` for any device that provides a usable RTSP or RTSPS video stream. `rtsp_sub` is optional with main-stream detection, and required with low-stream detection. If no substream exists, browser low view uses the main source. ONVIF devices can supply their profile URLs during installation. ONVIF discovery is outside this generator.

```json
{
  "cameras": [
    {
      "id": "entrance",
      "name": "Entrance",
      "channel": 1,
      "rtsp_main": "${ENTRANCE_MAIN_RTSP}",
      "rtsp_sub": "${ENTRANCE_SUB_RTSP}",
      "detect_stream": "low",
      "video_codec": "h264"
    }
  ]
}
```

Set the two referenced variables in the site's ignored `.env`. Use percent-encoded usernames and passwords within RTSP URLs. Variables use the explicit `${NAME}` form and resolve on the server while generating config. Source URLs never enter the public labels file. URL fragments are rejected because go2rtc treats them as producer options. Generated YAML uses JSON-quoted strings, preserving characters such as `&`, quotes and literal `$`.

A site with only explicit RTSP URLs needs no shared camera credentials or `NVR_HOST` to generate its configuration. The web app uses its configured camera list when the NVR is unavailable. Continuous recording remains an NVR responsibility under the supplied event-only retention settings. A standalone camera needs a separate recording policy or recorder if continuous archive is required.

Run `scripts/prepare-config.sh`, inspect the generated configuration locally, and restart the relevant containers after a change. Files are staged before installation and created with restrictive permissions. Keep generated YAML and the real camera list out of version control.

The Frigate [camera configuration](https://docs.frigate.video/configuration/cameras/) and [FFmpeg presets](https://docs.frigate.video/configuration/ffmpeg_presets/) describe detection/record roles and codec-specific QSV presets. This project pins Frigate 0.17.2. Validate generated files against that version before rollout.

## Host validation on 20 December 2026

The generator has 16 passing regression and integration tests covering legacy main-stream behavior, mixed generic and Dahua cameras, substream detect/main-stream record roles, codec selection, independent recorder channels, secret expansion, invalid URLs, YAML key injection, file permissions and preserving the previous files when validation fails. Run `python3 -m unittest discover -s tests -v` from the repository root.

The host exposes an Intel GPU at `renderD128` and a separate NVIDIA GPU at `renderD129`. Its running go2rtc instance has eight main and eight substream aliases. Bounded probes of all 16 raw aliases returned RTSP `404` with no video metadata. Separate TCP connection checks to each of the eight source camera RTSP ports timed out. Attempts to decode 2, 4 and 8 streams therefore failed before video decoding began. No camera media was stored, and the live services were left running.

These checks establish a source connectivity blocker. They provide no measured throughput advantage, detection-quality result or capacity certification for a smaller computer. Repeat the comparison when those cameras are reachable, then compare representative events before enabling low-stream detection at a site. Sanitized probe and decoder results are retained outside version control.

### Synthetic Intel decode measurements

With the cameras unreachable, an isolated synthetic test generated H.264 `testsrc2` video at 15 fps and decoded either 1920×1080 main video or 640×360 substream video using Intel VAAPI on the test host. Each process scaled to 640×360, sampled 3 fps and discarded output. Each combination ran twice with a four-second real-time input. All 120 decoder processes completed successfully across eight stream-count and resolution combinations, each repeated twice. This tests the Intel video path independently of the RTX GPU.

The values below are the mean of two runs. CPU seconds are summed across decoder processes. Memory is the sum of each process's peak resident memory, which is an upper estimate rather than a simultaneous process-memory measurement. Shared memory may be counted more than once. GPU memory is excluded.

| Streams | Input | CPU seconds | Summed peak process memory MiB |
| --- | --- | --- | --- |
| 2 | 640×360 | 0.18 | 118.5 |
| 2 | 1920×1080 | 0.23 | 142.6 |
| 4 | 640×360 | 0.29 | 236.7 |
| 4 | 1920×1080 | 0.38 | 284.4 |
| 8 | 640×360 | 0.52 | 473.8 |
| 8 | 1920×1080 | 0.74 | 571.1 |
| 16 | 640×360 | 1.19 | 945.5 |
| 16 | 1920×1080 | 1.88 | 1136.2 |

These short tests demonstrate that the available Intel video path handles up to 16 synthetic streams for this workload. They do not establish Frigate capacity, object-detection accuracy, real-camera H.265 compatibility, long-term thermal stability, recording I/O or N100/N150 performance. Real-time pacing also prevents inferring maximum decode speed from elapsed time. Camera connectivity and an actual detector workload remain prerequisites for deployment sizing.

### Official Frigate image validation

The official `ghcr.io/blakeblackshear/frigate:0.17.2` amd64 image was downloaded into the isolated Ubuntu test directory. Its manifest matched the official image index, all ten compressed layer digests and uncompressed layer diff IDs passed verification, and Docker loaded image ID `sha256:fefe344ea78b6589c5a40c146b56d23449e35cc169408f3822657b89e8a5b585`. The verified amd64 manifest is `sha256:06e48c72f5af2887eafff09a4c53e8df9238827ae9e8df811cbdeaab1c7a4330`.

The first verification attempt stopped after three seconds when CPU package temperature reached 92°C. After a two-minute unloaded break, the retry limited Python work to about 15% of one CPU core and streamed image data at no more than 24 MiB/s. Verification and import completed in 528 seconds, with 176 temperature samples ranging from 58°C to 68°C. Tests require AC power and a CPU temperature below 78°C for 30 seconds before starting, monitor every three seconds, stop at 90°C or AC loss, and leave at least 120 seconds between compute phases. No host services or daemon settings were changed. All Mac image staging files were released after their Ubuntu copies were verified.

The image's actual `FrigateConfig.parse_yaml(..., install=False)` parser accepted generated high, low and mixed profiles, each with two cameras. Parsed input roles matched the intended combined or split detect/record configuration. The isolated parser container had networking disabled, no published ports, a 1 GiB memory limit and a 0.5 CPU quota. It used the standard runtime with NVIDIA device visibility explicitly disabled. Validation completed in three seconds after the thermal gate cleared.

### Synthetic Frigate runtime results

Three bounded smoke runs used Frigate API version `0.17.2-3d4dd3a`, the existing YOLOv9-t 320 ONNX model, synthetic files, Intel `renderD128`, a 0.5 CPU quota, 3 GiB memory and 256 MiB shared memory. Containers had networking disabled, no published ports, the standard runtime and NVIDIA visibility disabled. Each run collected three FPS samples eight seconds apart, then tested a manual event. All test containers were stopped and removed. No real camera footage was stored and the live stack was unchanged.

| Synthetic case | Capture FPS | Process FPS | Skipped FPS | Detector FPS |
| --- | --- | --- | --- | --- |
| QSV H.264 | 0 | 0 | 0 | 0 |
| VAAPI H.264 and HEVC, test pattern | 3.0–3.1 | 3.0–3.1 | 0 | 0 |
| VAAPI H.264, moving box | 3.0–3.1 | 0.2 | 2.8–2.9 | 0 |
| VAAPI HEVC, moving box | 3.1 | 0.2 | 2.9 | 0 |

The QSV run failed with repeated decoder `get_buffer()` / invalid image-parameter errors. Both VAAPI cameras explicitly overrode the hardware preset while the global QSV default remained unchanged. This verifies the per-camera fallback with mixed H.264 and HEVC streams on this host. It does not establish support for every codec profile or camera. The generator's `hwaccel: "vaapi"` selector provides this choice without changing existing QSV defaults.

Both VAAPI runs created a manual five-second `person` event successfully and retrieved its event metadata and MP4 clip with HTTP 200. FFprobe confirmed H.264 1920×1080 clips of 7,332,775 and 5,756,508 bytes while the detection inputs were 640×360. These events were created through the API and provide no evidence of automatic person recognition. The isolated test enabled one day of continuous retention to ensure a source recording; the supplied production configuration remains event-only.

The moving-box fixture began with five seconds of black to allow motion calibration. It exposed a detector integration blocker: both streams continued capturing about 3 fps, while processing dropped to 0.2 fps and 2.8–2.9 fps were skipped. Detector throughput stayed zero. The reported 10 ms `inference_speed` was an unchanged startup value and is not a measured inference latency. These smoke runs did not pass the full detector acceptance checks.

A separate probe in the same official image, with the same Intel device, model and 0.5 CPU quota, successfully enumerated `GPU.0`, read the `[1,3,320,320]` input / `[1,84,2100]` output model and compiled it in 19.42 seconds. Three zero-input calls returned finite outputs in 17.808, 6.423 and 13.108 ms. The full probe completed in 21 seconds at 62°C. This verifies standalone OpenVINO GPU execution; the half-core Frigate configuration still failed to process motion at the target rate. Neither the call timings nor the decode results certify sustained detection throughput or deployment capacity.

## Two-core retest with detector activity

On 20 December 2026 the [packaged synthetic reproduction](../scripts/frigate-smoke/README.md) ran for 123 seconds on Ubunex with a two-core CPU quota across six efficiency cores and a 3 GiB memory limit. It used the same pinned Frigate image, Intel GPU, YOLOv9-t 320 detector and VAAPI mixed H.264 / HEVC moving-box fixtures. [Recorded samples, limits and checks](frigate-two-camera.json) include startup. The CPU package ranged from 63 to 76°C. No live camera configuration was changed.

- The first two statistics queries showed 0.2 skipped frames/s on each stream. The following eight showed zero skips and 3.0–3.1 processed frames/s. Polls were eight seconds apart. Some adjacent responses repeat the same server statistics.
- Both cameras issued detector requests. The OpenVINO inference statistic ranged from 8.24 to 8.42 ms. A manual event returned a 6,277,121-byte H.264 1920×1080 clip with HTTP 200. A moving square cannot establish person recognition accuracy.
- The two-core trial also used explicit CPU affinity and a longer sampling window. The evidence establishes a working combination, without identifying the minimum CPU quota. It does not certify 24-hour operation, thermal endurance, Wi-Fi reliability, a smaller processor or a higher camera count.

For production planning, start with low-resolution detection and a packet-copied main stream. On this host the two-camera combination worked with per-camera VAAPI. The five-camera trial below found HEVC failures. Validate the exact camera codec and bitstream before rollout. Keep compression/recorder recording independent from the detector. Repeat on the proposed appliance with day/night video, simultaneous motion and power recovery before quoting guaranteed capacity.

## Five-camera decoder trials

Ubunex, 20 December 2026. An isolated Frigate 0.17.2 container used a two-core quota across CPUs 18–23, 3 GiB of memory, no network and OpenVINO on the Intel GPU. The five 15 FPS detection fixtures used different 640×360 moving boxes, three H.264 and two HEVC. Each camera also recorded a separate copy of the same 1920×1080 H.264 loop. Frigate targeted 3 processed FPS. See the [reproduction harness](../scripts/frigate-smoke/README.md).

For each variant the [offline checker](frigate-pilot-acceptance.md) evaluates all 45 samples and a separate window dropping the first five polls for startup. Both windows must be reported. The workload requires at least 2.7 FPS, zero skipped FPS, at least 300 seconds of observations and detector activity per camera. Keep the log check separate because polling can miss a crash.

**VAAPI failed.** [Summary](benchmarks/five-vaapi.json) and [samples](benchmarks/five-vaapi.jsonl). The original 13 checks passed, including the primary camera's 1080p clip. All five cameras showed startup skips at polls 1 and 2. Even after startup, camera 4 fell to 2.2 processed FPS at polls 31 and 32. The retained log tail showed three FFmpeg crashes with surface sync errors across the two HEVC streams. This count is a lower bound. CPU package temperatures ranged from 62 to 80°C. The revised harness checks the whole available log and treats these errors as failures.

**Software decoding passed the post-startup window.** [Summary](benchmarks/five-software.json) and [samples](benchmarks/five-software.jsonl). The isolated retest confirmed all five active FFmpeg detection processes used software decode. All 17 harness checks passed with zero observed decoder errors. The 45-poll checker still failed for startup skips on polls 1 and 2. After removing the first five polls, all five cameras processed at least 3 FPS with no skips over 40 samples spanning 316.16 seconds. The CPU package ranged from 61 to 73°C. A manual event on each camera returned a 7,332,775-byte H.264 1920×1080 clip and eight decoded frames. The original run checked only the primary clip.

Both runs indexed 38 recording segments per camera in Frigate's recording database, with no positive inter-segment timestamp gaps in the index. The interval check used the difference between each segment start and the previous end, ordered by start per camera. The main video content was identical by design. Index continuity and clip prefixes cannot establish that every frame was present or validate source identity. Temporary synthetic segments were removed after these checks.

For this workload start with software decoding of low-resolution streams plus Intel GPU inference. Test on the actual appliance with real streams, day and night, before promising capacity. This single comparison does not isolate the driver fault, guarantee alert accuracy, establish minimum CPU size or prove a particular mini PC can sustain five streams. The 3 GiB limit applies to the Frigate container, excluding the host and the rest of the stack.

### One-core retest

[Summary](benchmarks/five-software-one-core.json) · [45 polls](benchmarks/five-software-one-core.jsonl)

The next run changed only the CPU quota from 2 to 1 with the same six eligible efficiency cores, 3 GiB container limit, software decoding, five mixed-codec substreams, Intel GPU detection and five packet-copied main streams. A quota limits aggregate CPU time. It does not pin the process to a single physical core or approximate a Raspberry Pi.

| Synthetic Frigate run | Full 45 polls | Last 40 polls | Lowest processed FPS after startup | Median reported detector ms after startup | Sampled CPU package °C |
| --- | --- | --- | ---: | ---: | --- |
| VAAPI, two-core quota | Fail | Fail | 2.2 | 8.51 | 62–80 |
| Software decode, two-core quota | Fail | Pass | 3.0 | 8.32 | 61–73 |
| Software decode, one-core quota | Fail | Pass | 3.0 | 8.54 | 56–68 |

At one core, polls 1 and 2 showed low processing rates and skips on every stream. The primary stream initially processed 1.4 FPS and skipped 1.8 FPS, compared with 2.8 and 0.2 respectively at two cores. The latter 40 samples spanned 316.66 seconds. No skipped frames were reported in that window. The full-run decoder log showed no crashes or read errors. Eight frames decoded from the start of each of five manual-event clips at H.264 1920×1080. Each camera had 39 recording segments indexed with no positive timestamp gaps. Temporary synthetic recordings were cleared after verification. All five clips and the reduced capture were retained.

For a pilot keep the higher quota through startup until detection readiness is verified. Neither quota meets an all-polls zero-skip requirement. An adaptive reduction after stable operation is a candidate for longer tests. The runs took place at different times with different ambient load. They cannot establish a temperature benefit or identify a minimum CPU. The container excludes the production gateway, browser aliases, archive processing and web API. Repeat the [five-camera harness](../scripts/frigate-smoke/README.md) with `FRIGATE_SMOKE_CORES=1` to test this configuration.

## Direct H.264 grid trial

For a camera whose low stream **already** plays as H.264 on the target phones and browsers, a go2rtc RTSP video alias can avoid the browser encoder. [Measured four-stream trial](benchmarks/browser-streams.json), 20 December 2026, Ubunex. This option affects the dashboard low profile only. High view, the original camera stream and recorder retention remain unchanged.

| Four simultaneous clients | FFmpeg H.264 re-encode | Direct H.264 |
| --- | ---: | ---: |
| Mean gateway CPU cores | 0.1775 | 0.0426 |
| Median HTTP first byte | 1.840 s | 0.151 s |
| Captured frames in eight responses | 854 | 889 |
| Pixel-exact frames in source order | 0 | 889 |
| Response bytes summed across all eight | 6,403,724 | 4,312,149 |

Mean gateway CPU fell **76.0%** for this fixture. It is the sum of container CPU seconds divided by the sum of capture wall times, including stream startup. The gateway's four FFmpeg source readers count toward both measurements. The difference is 0.135 CPU cores, not a whole-appliance power or camera-count multiplier. The sample includes two fresh trials per mode in encode/direct/direct/encode order, four clients per trial, 7-second MP4 requests, an aggregate two-core quota on CPUs 18–21 and 768 MiB container memory. The test used software encoding and one synthetic 640×360, 15 FPS, 8-bit YUV420 source repeated under four independent input paths. No audio, live network, device decoder, WebRTC, HLS or long-duration load was tested.

Each capture was independently decoded. SHA256 hashes of the decoded YUV frames were compared with the looping source at one fixed offset per response. All eight direct responses preserved the pixels and order from their respective join points. Seven began on frame zero. The eighth began on frame 15, missing the first second of source content. The re-encoded captures had different pixels. A hash mismatch does not quantify visible quality loss. HTTP first byte measures neither a rendered picture nor capture-to-screen latency. MP4 durations and frame counts vary with joining, buffering and source pacing.

A separate preliminary run using a six-second clip with just one keyframe delivered only **23 frames** on a direct connection before the seven-second capture ended. It failed the 60-frame minimum. The successful one-second-keyframe fixture also changed the encoding settings and source content, so this is a warning about startup, not a controlled estimate of the effect of GOP alone. Validate join time and continuity repeatedly. Do not change camera encoding on an installation based on this test.

### Enable only on verified streams

In the local ignored `.env`, supply a comma-separated list of camera IDs. Leave it empty for the original behavior.

```sh
LIVE_H264_LOW_COPY=entrance,counter
```

For these IDs the generated and dynamically registered low video alias is `rtsp://127.0.0.1:8554/<id>_low_src?video=h264#media=video`. This is loopback **inside go2rtc**, using the [pinned RTSP source and filter syntax](https://github.com/AlexxIT/go2rtc/blob/fa580c516efa95770be2137855c3c3cf19b8092b/README.md#source-rtsp). [Audio discovery](live-audio-cost.md) can still add an independent Opus source. Keep H.265, incompatible profiles and unverified cameras off the list. There is no automatic fallback for a mislabelled camera. For a planned deployment run `scripts/prepare-config.sh`, load the regenerated gateway configuration and recreate the web app with its updated environment. Verify cold startup, playback, audio and reconnection on the actual devices. To roll back, clear the list and repeat the same deployment procedure.

### Reproduce on the test host

Use only a disposable synthetic test file. This harness requires Docker on Linux with cgroup v2, the locally cached go2rtc 1.9.9 image, CPUs 18–21, curl, FFmpeg and FFprobe. It publishes only the test HTTP port on loopback, removes its container on exit and records one trial at a time. A complete report contains four passing trials. Inspect sensors and apply the host's cooling and workload limits.

```sh
work=$(mktemp -d)
ffmpeg -v error -nostdin -f lavfi -i 'testsrc2=size=640x360:rate=15' -t 6 -an \
  -c:v libx264 -preset veryfast -threads 1 -crf 23 -g 15 -keyint_min 15 \
  -sc_threshold 0 -bf 0 -pix_fmt yuv420p "$work/grid.mp4"
python3 scripts/bench_browser_streams.py "$work/grid.mp4" "$work/report.json"
```

The input mounts have distinct filenames because the [pinned exec producer](https://github.com/AlexxIT/go2rtc/blob/fa580c516efa95770be2137855c3c3cf19b8092b/internal/exec/exec.go#L65) uses the command to derive the internal RTSP path. Identical commands caused collisions and HTTP 404s in an early harness run.
