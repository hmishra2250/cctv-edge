# Camera streams and small edge computers

The generator accepts mixed RTSP cameras and preserves the existing Dahua fields. Camera IDs and positive, unique `channel` numbers remain required. For a generic camera, `channel` is the local UI slot. It does not add an NVR archive API to that camera. Archive playback and backfill continue to require a Dahua-compatible recorder.

Existing entries with `host` retain main-stream detection and shared `CCTV_USERNAME` / `CCTV_PASSWORD`. To read multiple channels through one Dahua recorder, set each entry's `host` to the recorder address and `rtsp_channel` to its source channel. `rtsp_channel` defaults to 1 for direct camera connections.

## Select a detection stream

Set `detect_stream` to `low` to decode the substream for detection. Frigate retains main-stream packets for event recordings, preserving clip resolution. Frigate snapshots use the detection stream, so snapshot detail decreases with the substream resolution. Omit `detect_stream` or set it to `high` to retain the previous behavior.

`video_codec` describes the detection stream and selects `preset-intel-qsv-h264` or `preset-intel-qsv-h265`. Its default is `h265`. The pipeline still requires an Intel GPU and the configured OpenVINO detector. Generic RTSP support does not add support for other GPU families.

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

The generator has 14 passing regression and integration tests covering legacy main-stream behavior, mixed generic and Dahua cameras, substream detect/main-stream record roles, codec selection, independent recorder channels, secret expansion, invalid URLs, YAML key injection, file permissions and preserving the previous files when validation fails. Run `python3 -m unittest discover -s tests -v` from the repository root.

The host exposes an Intel GPU at `renderD128` and a separate NVIDIA GPU at `renderD129`. Its running go2rtc instance has eight main and eight substream aliases. Bounded probes of all 16 raw aliases returned RTSP `404` with no video metadata. Separate TCP connection checks to each of the eight source camera RTSP ports timed out. Attempts to decode 2, 4 and 8 streams therefore failed before video decoding began. No camera media was stored, and the live services were left running.

These checks establish a source connectivity blocker. They provide no measured throughput advantage, detection-quality result or capacity certification for a smaller computer. Repeat the comparison when those cameras are reachable, then compare representative events before enabling low-stream detection at a site. Sanitized probe and decoder results remain on the test host under `~/Dev/2026/edge-frigate-test/`.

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

The official `ghcr.io/blakeblackshear/frigate:0.17.2` image pull was attempted for isolated schema validation. Several layers completed, while two layers retried and the image remained unavailable after about twelve minutes. The pull process was stopped, leaving no image download running from this test. Generated high, low and mixed camera fixtures and a parser script remain in the isolated test directory. Validation against Frigate's actual 0.17.2 parser remains pending, so the new profiles were not applied to the live stack.
