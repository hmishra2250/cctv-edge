# Synthetic video proxy smoke test

The isolated Ubunex test passed with the existing standalone CCTV Edge build,
Node v22.23.4, and the locally cached `alexxit/go2rtc:1.9.9` image. The checked
image ID and fixture hashes are recorded in
[`test_video_results.json`](../scripts/test_video_results.json).

The test uses generated H.264 MP4 fixtures. It starts a second web process with
a temporary dummy account, camera metadata containing only `synthetic`, empty
NVR connection settings, and `GATEWAY_READ_ONLY=true`. The web listener and
published gateway API bind to loopback on separately allocated ports. The
container reads fixtures and config through read-only mounts. It never opens a
real camera, changes the running application, or downloads an image.

| Check | Observed result |
| --- | --- |
| Stream without a session | HTTP 401 |
| Dummy form login | HTTP 303 and a session cookie |
| Authenticated unlisted stream name | HTTP 404 |
| High stream through `/api/streams/synthetic/api/stream.mp4` | HTTP 200, H.264, 1920×1080 |
| Low stream through the same application proxy | HTTP 200, H.264, 640×360 |
| Each live capture | 20 seconds, crossing the former 15-second proxy timeout |
| FFprobe inspection | More than 290 readable frames per capture |
| Independent FFmpeg decode | 10 frames decoded per capture |
| Response metadata | `video/mp4` and `Cache-Control: private, no-store` |
| Cleanup | Owned Node process and Docker container removed, temporary cookies/media deleted |

`curl` exit 28 is expected because the test deliberately closes an ongoing live
stream at its capture deadline. The test additionally checks that the response
remains open for at least 16 seconds and that captured video decodes.

Run on Ubunex using the existing fixtures and standalone build.

```sh
python3 ~/Dev/2026/edge-frigate-test/test_video_smoke.py \
  --fixtures ~/Dev/2026/edge-frigate-test \
  --server ~/Dev/2026/cctv-edge-pilot/apps/web/.next/standalone/server.js \
  --node ~/.nvm/versions/node/v22.23.4/bin/node \
  --output ~/Dev/2026/edge-frigate-test/video-smoke-results.json
```

The source script is [`scripts/test_video_smoke.py`](../scripts/test_video_smoke.py).
It needs existing Docker, curl, FFprobe, FFmpeg, the pinned local image, Node,
the built server, and `synthetic-high.mp4` / `synthetic-low.mp4`. A run captures
both streams sequentially for approximately 40 seconds. Ports are chosen from
the available loopback port range. Another process claiming a selected port
before startup causes a failed run rather than changing an existing listener.

This validates HTTP authentication and the gateway-to-web fragmented MP4 data
path against the existing build. It does not exercise Safari/iPhone playback,
Android playback, HLS, WebRTC, real camera codecs, NVR discovery, camera control,
multiple simultaneous viewers, or sustained production capacity. Those require
separate device and site acceptance tests.
