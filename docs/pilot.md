# Read-only gateway pilot

The pilot runs beside a Docker-based installation. It binds only to 127.0.0.1 on port 3188 and reads the existing local go2rtc gateway on port 1984. It discovers paired high and low aliases, assigns temporary numbered labels in alphabetical order, reuses the existing web login and generates an independent session secret. The numbers are display slots. They do not identify recorder channels.

The startup helper expects a trusted operator with Docker access on a single-user host. It passes the login to the web process in memory and excludes camera and recorder credentials. The web process gets no Docker socket. Keep secrets off the command line. The helper assumes the original container is named `cctv-edge-app-1`. Change the server-side deployment for other names.

Build under `~/Dev/2026/cctv-edge-pilot` with Node 22.

```sh
cd apps/web
npm ci
npm run build
cp -R public .next/standalone/
cp -R .next/static .next/standalone/.next/
cd ../..
python3 scripts/pilot_web.py
```

The optional user unit in `scripts/cctv-edge-pilot.service` uses the test host's Node path and enables local model highlights. Adjust the path for other hosts. Access locally or through an SSH tunnel over a private network.

```sh
ssh -N -L 3188:127.0.0.1:3188 user@edge-host
```

Open `http://127.0.0.1:3188`. This pilot has no link to the live backfill queue, Frigate database or NVR archive. The authenticated live viewer can request an existing browser alias. The API cannot register raw aliases or playback sessions in this mode. Stop the pilot with `systemctl --user stop cctv-edge-pilot` when using the user unit. The original containers keep running.

## Evidence from the trial

The production build returned 200 for the installation manifest and 401 for unauthenticated camera access. With the existing login it returned eight aliases and private, no-store headers. The gateway responded, all eight source RTSP connections timed out and the detector was disabled. Successful authentication and a gateway response do not establish working video.

Run `python3 scripts/bench_decode.py` on an Intel VAAPI host with GNU time and FFmpeg to repeat the synthetic decode test. It uses temporary generated clips and writes `synthetic-results.json` in the current directory. The [recorded measurements](benchmarks/synthetic-results.json) include two runs per combination. [Stream notes](streams.md) explain interpretation and missing checks.

Before selling an installation, test private HTTPS, real-device playback and audio, simultaneous motion, small-object recall, disk retention and power recovery on the exact target machine. Verify the pinned Frigate configuration against its running version. The supplied Android build uses a development key. Customer distribution needs release signing, appropriate model distribution rights and a supported update process.

## Optional Wi-Fi guard for the read-only pilot

Set `SITE_EXPECTED_SSID` in a private user service override on a Linux pilot that reaches its cameras over Wi-Fi. Leave it unset for wired or routed installations. The pilot uses `/usr/bin/nmcli` to check cached associations without requesting scans. The access point name stays server-side. Every new authenticated MP4 request checks the association before contacting the gateway. A mismatch or unreadable association returns 503. The browser displays the problem, releases its players and checks again every 30 seconds while visible. After a confirmed match the players reconnect. A matching name does not prove that the network is trusted or that the recorder is reachable.

This option is scoped to the isolated pilot with `GATEWAY_READ_ONLY=true`. It does not change NetworkManager or stop background activity in an existing recorder, gateway, worker or other dashboard. [Installer diagnostics](network.md) check the network path independently. Never put a Wi-Fi password in this setting.

An authenticated WebKit run on the updated Ubuntu pilot confirmed eight channels, both four-camera pages, a clear server Wi-Fi warning, zero video elements and zero stream requests during a mismatch. A direct authenticated MP4 request returned 503 and private, no-store headers. The bilingual event count fallback returned exact fixture totals with the optional model service stopped. This check used an iPhone-sized WebKit viewport. Physical reconnection to the site and a real camera playback test remain outstanding.
