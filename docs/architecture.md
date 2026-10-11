# Architecture

This describes what is built and running today: one edge computer on the same LAN as the NVR and the cameras. There is no cloud component.

## Roles

- **NVR:** the system of record. It records every camera continuously and keeps its own retention. The app never moves continuous recording off the NVR.
- **Edge computer:** an x86 Linux PC with an Intel iGPU. It runs the web app, go2rtc, Frigate and a host worker (see [hardware.md](hardware.md) for the sizing and the target box).
- **Browser:** talks only to the web app.

## Services

All containers are defined in `docker-compose.yml` and share one private bridge network.

| Service | Ports | Notes |
| --- | --- | --- |
| `app` (Next.js) | `APP_PORT` (default 3100) | The only service published on the network. Reads camera labels from `config/generated/cameras.json`. Writes backfill jobs to `data/backfill/`. No Docker socket. |
| `go2rtc` | 1984 and 8555 on 127.0.0.1 only | RTSP restreaming and H.264 MP4 output for the browser. Its config holds camera credentials and is generated, git-ignored and mode 600. |
| `frigate` | none | Live detection. Database and media in `data/frigate/`. |
| `frigate-night-replay` | none | Started on demand by the host worker for backfill. Separate database and media in `data/frigate-night-replay/`. |

The host worker (`scripts/backfill-worker.py`) and the evidence exporter (`scripts/export-live-evidence.py`) run as systemd user services installed by `scripts/install-backfill-worker.sh`. They are the only parts that run Docker commands.

## Configuration

- `.env`: app login, camera and NVR accounts, `NVR_HOST`, `TIME_ZONE`.
- `config/cameras.json`: the camera list (id, display name, NVR channel, camera address, optional Frigate settings).
- `scripts/prepare-config.sh` renders `config/*.yaml.template` into `config/generated/` with `scripts/camera_config.py` and `envsubst`.
- The time zone matters because the NVR's archive API works in local wall-clock time. `TIME_ZONE` must match the NVR's clock.

## Camera discovery

The app reads the NVR's `RemoteDevice` table (`configManager.cgi`) at startup and every minute. Each enabled camera with an IP address becomes a camera in the dashboard, keyed by its NVR channel. Ids and names come from `config/cameras.json` when the channel is listed there, otherwise `camera_<channel>`. For each discovered camera the app registers four go2rtc streams (`<id>_low_src`, `<id>_high_src` and their H.264 versions) and checks whether the camera sends audio.

`prepare-config.sh` also writes the streams for the configured cameras into the go2rtc config, so detection starts without anyone opening the web app. Frigate only runs on the cameras in `config/cameras.json`.

## Media paths

- **Live view:** go2rtc reads the camera over RTSP: the main stream for HD, the substream for SD and for the grid view. The browser loads `/api/streams/<camera>/api/stream.mp4?src=<stream>` into a `<video>` element; the app checks the session and the stream name, then proxies go2rtc's fragmented MP4 output. When the camera has a microphone, its audio is mixed in as Opus with a fixed +20 dB gain for the browser only.
- **Playback:** the app opens an RTSP playback session on the NVR (`/cam/playback`) starting at the chosen time, registers it in go2rtc under a new, unique stream name, and the browser plays it through the same MP4 route. Each seek gets a new stream; the old one is removed after 20 seconds. The app probes the requested interval with ffprobe and adds audio only if the recording has it.
- **Timeline:** recordings come from the NVR's `mediaFileFind.cgi`. All searches go through one queue because the recorder allows one search per account at a time. Hover previews are single frames from a short NVR playback, cached in ten-second buckets.
- **Detection:** Frigate reads `<id>_high_src` from go2rtc, decodes it with Intel QSV, scales it to 640x360 and runs YOLOv9-tiny (OpenVINO on the GPU) on 3 frames per second. It tracks person, car and motorcycle. The same connection provides the recording packets for Frigate's short event recordings (kept 3 days).
- **Event evidence:** the evidence exporter takes each finished event, cuts the interval from 5 seconds before to 10 seconds after it (60 seconds at most) from Frigate's 1080p recording, or from the NVR archive for backfilled events, and encodes H.264 with AAC audio when present. It also saves a JPEG still and a 640-pixel WebP. Selecting an event that has no clip yet puts it at the front of the queue. Clips are deleted after `EVENT_EVIDENCE_RETENTION_DAYS` (default 30).
- **Backfill:** see below.

## Backfill

1. The web app writes a job file (cameras, start, end, mode) to `data/backfill/`.
2. The host worker runs `scripts/start-night-replay.sh`, which checks the NVR login once, then runs `scripts/prepare-backfill-media.py`.
3. For each camera, that script finds the archive files with `mediaFileFind.cgi`, downloads them with `RPC_Loadfile` (credentials go to curl on stdin), remuxes the recorder's DAV files into seekable Matroska, trims them to the requested range, and encodes a 640x360, 2 frames per second file. It records how each part of that file maps to the original NVR time. Unreadable segments are skipped and counted.
4. `start-night-replay.sh` then starts the `frigate-night-replay` container on those files at real-time speed and stops it after one pass.
5. The worker maps each detection back to its original time, stores the events, and has the evidence exporter make clips from the NVR archive.

Prepared files are kept until the job changes, so a cancelled or failed job resumes. A coverage record (`data/backfill/live-coverage.json`, written by the app every minute from Frigate's stats) tracks when live detection was running, so the Backfill page can show which recorded time was processed live, which by backfill, and which not at all.

## Moving to other hardware

These parts do not depend on the hardware: the web app and its APIs, camera discovery and ids, the NVR archive handling, event storage and the backfill flow. These parts do: the Frigate `detectors` and `model` blocks, the `ffmpeg.hwaccel_args` presets, the device mapping in `docker-compose.yml`, the QSV encode in `scripts/prepare-backfill-media.py` (it falls back to software encoding), and `scripts/prepare-model.sh`. A Hailo, Coral or other Frigate-supported detector needs its own versions of those.

## Not built

Earlier plans described a cloud side (hosted dashboard, cloud storage and database, an upload worker, tunnels for remote viewing). None of it exists, and the app does not need it. For remote access today, put the edge computer on a private network such as Tailscale and expose only the app port.
