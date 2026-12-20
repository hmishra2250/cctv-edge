# CCTV Edge

## Plan and test an installation

Run the [independent CCTV core checks](docs/evaluation-tracks.md) with `python3 scripts/evaluate.py --output data/evaluation/core-001`. Optional summary integration has its own evaluation command. General Qwen benchmark results belong to Edge Model Lab.


- [Test an actual box and compare three paired trials](docs/field-qualification.md) or [run an isolated 1–128 stream smoke test](scripts/frigate-smoke/README.md).
- [Build and qualify an appliance](docs/appliance.md), [compare assembled Indian hosts](docs/appliance-sourcing.md) and [probe available accelerators](docs/hardware-probe.md).
- [Audit LibreYOLO and other detector options](docs/detector-options.md), [review multi-camera tracking](docs/tracking-research.md) and [check recording pixels and timing](docs/verify-recording.md).

- [Select compute](docs/low-cost-compute.md), [size storage and check recorder limits](docs/storage-market.md), and [budget cable, PoE, network and UPS](docs/wiring.md).
- [Measure bitrate from sample recordings](docs/audit-recordings.md) without connecting to cameras.
- [Calculate mixed recording requirements](docs/storage-profiles.md) from measured camera groups. The [sample CSV](docs/storage-example.csv) separates the archive from evidence copies.
- [Review after-hours activity, long tracks and repeated activity](docs/incident-review.md) using the dashboard and offline queue.
- [Check what must pass before a sale](docs/acceptance.md), including detection quality and failure recovery.

## Edge pilot

- [Browse 135 site sizes](docs/site-matrix.csv), [Indian market examples](docs/india-market.md) and [recorder limits](docs/recorder-options.md). Counting channels alone misses bandwidth, drive and analytics constraints.
- [Check the mixed H.264 and HEVC Frigate test](docs/streams.md#two-core-retest-with-detector-activity). Both streams reached 3 FPS with detector activity at a two-core quota on Ubunex.
- [Review the five-camera retest](docs/streams.md#five-camera-decoder-trials). Software decoding kept all five 360p feeds at 3 FPS or higher after startup with Intel GPU inference. The first two polls still showed skips. VAAPI had three HEVC crashes.
- [Compare one and two CPU cores](docs/streams.md#one-core-retest) for the five-feed synthetic test. A one-core quota sustained the same steady throughput with greater startup losses.
- [Compare direct H.264 and re-encoding](docs/streams.md#direct-h264-grid-trial) on four simultaneous low streams. Pixel checks include join offsets and startup failures.
- [Reduce background polling](docs/mobile.md#reducing-background-work) and [control microphone discovery](docs/live-audio-cost.md) on larger sites.
- [Check a pilot capture](docs/frigate-pilot-acceptance.md) for missing cameras, skipped frames and sustained detection throughput.
- [Review CPU motion tests](docs/motion-loop.md) for timing, event recall and rejected settings on synthetic scenes.
- [Check the installation network](docs/network.md) before connecting a recorder. [Verify the authenticated video path](docs/video-smoke.md) with synthetic feeds when the site is unavailable.
- [Check Indian hardware prices](docs/india-prices.md), [price a five-camera site](docs/india-five-camera.md) and [try four priced recorder packages](docs/india-retail-sample.csv).
- [Compare uniform and mixed recorder packages](docs/compare-recorders.md) using the [supplier CSV template](docs/vendor-template.csv).
- [Plan any site from 1 to 128 cameras and beyond](docs/varanasi.md). Reuse the recorder for continuous video where available. [Calculate and print an INR estimate](docs/site-quote.md).
- [Configure generic RTSP streams and optional substream detection](docs/streams.md). NVR archive and backfill require a compatible Dahua API. Other RTSP devices can supply live video and detection.
- [Install the web app](docs/mobile.md), or evaluate the [Android](apps/android/README.md) and [iPhone](apps/ios/README.md) clients with a trusted private HTTPS origin.
- [Review bilingual detection counts](docs/summary.md). An optional local model ranks highlights. The app checks the categories and computes every number.
- [Pilot checks and rollback](docs/pilot.md) cover the isolated read-only gateway setup and current gaps.

## Original installation

Local web console for a CP Plus or Dahua NVR: live view, Frigate object detection and archive backfill, with nothing exposed to the internet.

CCTV Edge is a web console for an existing CP Plus (Dahua-compatible) NVR, running on a computer on the same local network. It reads the list of cameras from the recorder, shows them live in the browser, and runs Frigate with a YOLOv9-tiny model to detect people, cars and motorcycles. The NVR keeps recording continuously; this app keeps only a short clip around each detection, saved in a format every browser can play. When the detector was down or missed something, it can go back over the recorder's archive: it downloads the stored files, runs them through a separate detector, and puts the results on the same timeline as live events. Only the console is reachable on the network; camera passwords stay in a local, git-ignored file, and the camera, Frigate and go2rtc services are never exposed. The tested host is a Linux laptop with an Intel GPU. Qualify each smaller appliance before deployment.

## Hardware

- **Tested:** an x86 Linux PC (a laptop) with an Intel integrated GPU. Frigate runs the detector with OpenVINO on the GPU and decodes video with Intel Quick Sync. `docker-compose.yml` maps `/dev/dri/renderD128` into the Frigate containers, and the config templates use the OpenVINO detector and the Intel QSV presets.
- **Target:** qualify refurbished Intel and N100/N150 mini PCs using representative camera streams. See [docs/hardware.md](docs/hardware.md) for the sizing, the reasons a Raspberry Pi 5 is not the target, and `scripts/sizing.py`, which estimates the load on a smaller box from the current machine's Frigate statistics before you buy one.
- **Recorder:** a CP Plus or other Dahua-compatible NVR. The app uses the Dahua HTTP API (`configManager.cgi`, `mediaFileFind.cgi`, `RPC_Loadfile`) and the Dahua RTSP paths (`/cam/realmonitor`, `/cam/playback`).

## What it does

- Lists the cameras the NVR reports as enabled, and refreshes the list every minute.
- Shows one camera or a grid of cameras live, from the camera's main stream (HD) or substream (SD), with camera audio when the camera has a microphone.
- Shows the NVR's recordings for a day on a timeline, with a preview image when you hover over it, and plays recorded video from the NVR.
- Runs Frigate on every camera listed in `config/cameras.json` to detect people, cars and motorcycles, and shows those events on the same timeline and on an Events page.
- Exports a short 1080p H.264 clip, a JPEG still and a small WebP image for each event, so every event plays in any browser.
- Finds periods where the NVR recorded motion but Frigate has no event, and lets you queue a backfill job for them (or for any range up to 24 hours). Jobs survive restarts and can be cancelled and resumed.
- Shows per-camera detector statistics on a System page.

## How it works

Five parts run on the edge computer:

| Part | What it does |
| --- | --- |
| Web app (`apps/web`, Next.js) | Login, dashboard and API. The only service with a port on the network. |
| go2rtc | Reads each camera's RTSP streams and makes H.264 MP4 versions for the browser. Listens on 127.0.0.1 only. |
| Frigate | Object detection, event records, snapshots and short recordings. No published ports. |
| Archive replay (Frigate, started on demand) | A second Frigate instance with its own database that runs backfill jobs over downloaded archive files. |
| Host worker (`scripts/backfill-worker.py`, systemd user service) | Runs backfill jobs and exports event clips. The web app writes job files to `data/backfill/`; it has no access to Docker. |

Media paths:

- **Live view:** go2rtc reads the camera directly over RTSP (main stream for HD, substream for SD). The browser plays a fragmented MP4 stream from go2rtc through the app's authenticated `/api/streams/...` route into a `<video>` element. The grid view uses the substreams.
- **Playback:** the app asks the NVR for an RTSP playback session at the chosen time, registers it in go2rtc as a one-off stream, and the browser plays it the same way as live view.
- **Detection:** Frigate reads each camera's main stream through go2rtc, scales it down to 640x360 on the GPU, and runs YOLOv9-tiny on 3 frames per second. Continuous recording stays on the NVR; Frigate keeps 3 days of event recordings.
- **Event evidence:** after an event ends, the host worker cuts a clip from 5 seconds before to 10 seconds after it (60 seconds at most) and encodes it to H.264. Clips are kept for 30 days by default (`EVENT_EVIDENCE_RETENTION_DAYS`).
- **Backfill:** the worker finds the archive files for the requested range through the NVR HTTP API, downloads them, converts them to seekable Matroska, scales them to 640x360 at 2 frames per second, and plays them through the archive replay instance. Detections are mapped back to their original NVR time. This works with recorder firmware that allows file download but rejects RTSP archive playback.

More detail is in [docs/architecture.md](docs/architecture.md).

## Set up

You need Docker with the Compose plugin, Python 3.12 or newer, `envsubst` (from `gettext`), `curl`, and `ffmpeg` on the host (the backfill worker uses it), plus systemd user services for the worker.

```bash
cp .env.example .env
# Set the app login, the camera and NVR accounts, NVR_HOST and TIME_ZONE.

cp config/cameras.example.json config/cameras.json
# List your cameras (see below).

./scripts/prepare-config.sh      # writes git-ignored files to config/generated/
./scripts/prepare-model.sh       # builds the detection model locally (see Licenses)
docker compose up -d --build
./scripts/install-backfill-worker.sh
```

Open `http://<edge computer>:3100` (or set `APP_PORT`). `.env`, `config/cameras.json` and everything under `config/generated/` and `data/` are git-ignored. Do not commit them.

### The camera list

`config/cameras.json` is the one place the camera list is set:

```json
{
  "cameras": [
    { "id": "front_door", "name": "Front door", "channel": 1, "host": "192.0.2.11" },
    { "id": "camera_2", "name": "Camera 2", "channel": 2, "host": "192.0.2.12" }
  ]
}
```

- `id`: lowercase letters, digits and underscores. Used for stream and Frigate camera names.
- `name`: what the dashboard shows.
- `channel`: the camera's channel number on the NVR. It links the NVR's recordings to the camera.
- `host`: the camera's own IP address. go2rtc and Frigate read the camera directly, so a problem with NVR playback does not stop live view or detection.
- `frigate` (optional): extra Frigate settings for this camera, such as a motion or object mask. See the comment in `config/frigate.yaml.template`.

`prepare-config.sh` writes the go2rtc and Frigate camera blocks from this file, and a list of ids and names that the web app reads. Run it again and restart the stack after you change the file.

The dashboard keeps configured aliases and adds cameras discovered on unused NVR channels, including ones that are not in `config/cameras.json` (they appear as `camera_<channel>`). Detection and backfill only cover the cameras listed in the file.

### Time zone

The NVR searches and names its archive in local time. Set `TIME_ZONE` in `.env` to the zone the NVR's clock uses, as an IANA name such as `Europe/Berlin`. The default is `UTC`.

### Separate NVR account

If the NVR account is different from the camera account, set `NVR_USERNAME` and `NVR_PASSWORD` in `.env`. Discovery, the timeline, previews, playback and backfill then use the NVR account.

## Archive backfill

The Backfill page queues jobs for one, several or all cameras. Its gap scanner compares the NVR's motion recordings with Frigate's events and suggests the periods that have motion but no event; nothing starts until you queue it. Suggested jobs download only the NVR's motion recordings. Custom jobs download everything in the range, so you can check a period even when the recorder missed the motion.

The page shows each camera's progress (segments downloaded, segments skipped because the recorder file was unreadable, encoding progress) and an estimate of the time left. Prepared cameras are kept, so a cancelled or failed job resumes where it stopped. Backfill data is kept apart from the live detector under `data/frigate-night-replay/`; allow disk space for the range you ask for.

From the command line:

```bash
./scripts/start-night-replay.sh 2026_01_01_18_00_00 2026_01_02_06_00_00   # NVR local time
python3 scripts/report-night-replay.py
```

## Develop the dashboard without cameras

```bash
cd apps/web
npm install
cat > .env.local <<'EOF'
APP_USERNAME=admin
APP_PASSWORD=choose-a-long-password
APP_SESSION_SECRET=choose-at-least-32-random-characters
EOF
npm run dev
```

Open `http://localhost:3000` and sign in with those values. Without the service URLs and NVR settings the app shows placeholder cameras and does not contact any equipment. Do not copy the root `.env` (camera and NVR credentials) into `apps/web/`; `apps/web/.dockerignore` keeps `.env*` files out of the image build.

Checks: `npm run lint`, `npm run typecheck` and `npm test` in `apps/web`.

## Security notes

- Only the web app publishes a port. go2rtc listens on 127.0.0.1; Frigate has none. Do not port-forward the NVR, the cameras or these services.
- Sessions are HMAC-signed, httpOnly, SameSite=strict cookies; middleware checks every route, and the media proxy only serves the app's own stream names.
- Camera and NVR credentials live in `.env` and in the generated files under `config/generated/` (mode 600). They are not sent to the browser.
- The login has no rate limiting. Keep the app on a trusted LAN, or put it behind a private network such as Tailscale for remote access.
- The job folders under `data/backfill/` are world-writable so the web container and the host worker can share them. Restrict them to a shared group if other users can log in to the edge computer.

## Licenses and third-party components

This project is released under the [MIT License](LICENSE).

It runs these projects as containers; it does not include or modify their code:

- [Frigate](https://github.com/blakeblackshear/frigate) (MIT): detection, events, snapshots and retention. Pinned to 0.17.2 in `docker-compose.yml`.
- [go2rtc](https://github.com/AlexxIT/go2rtc) (MIT): RTSP restreaming and browser streams.

The web app uses Next.js and React (both MIT).

**Detection model.** The detector is YOLOv9-tiny from [WongKinYiu/yolov9](https://github.com/WongKinYiu/yolov9), which is licensed under GPL-3.0. `scripts/prepare-model.sh` downloads the YOLOv9 source and weights at build time and exports the ONNX model into the git-ignored `data/frigate/model_cache/`. The model file is a GPL-3.0 work: never commit it to this repository or distribute it with this project. The export steps in `scripts/prepare-model.sh` are adapted from [Frigate's object detector documentation](https://docs.frigate.video/configuration/object_detectors).
