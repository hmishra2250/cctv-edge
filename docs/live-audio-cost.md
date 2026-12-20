# Audio discovery at larger sites

The web server automatically checks camera audio before registering the browser aliases. Each camera checks its low profile first, then its high profile if needed. An inactive profile may need a temporary MP4 consumer to expose its negotiated media tracks. The consumer is aborted and its body cancelled after inspection.

Discovery now uses at most four camera workers per server process. Each worker checks one profile at a time and releases its temporary consumer before continuing. Concurrent provisioning calls share the same promise. Successful capability discovery is cached for ten minutes. This prevents a large site from opening all inactive cameras at once. Existing small installations still receive discovered audio capabilities in the initial server response.

## Video-only installations

The Compose app passes this setting through from the deployment environment. Set it in the local .env and recreate the app container, or restart the standalone process with this variable.

```sh
LIVE_AUDIO_DISCOVERY=false
```

This skips both profile metadata requests and discovery MP4 consumers. Browser aliases are registered with video sources only and camera capabilities report `audio.live=false`. A previous cached audio result is excluded. The variable is server-side and does not contain credentials. Omit it to retain automatic microphone discovery. The read-only gateway pilot continues to skip stream provisioning and discovery.

This option controls automatic discovery and browser audio registration. It does not stop source recording, remove audio from existing recorder files or prevent another service from accessing microphones.

## First-load tradeoff

The page and camera API await provisioning. With automatic audio enabled, limiting concurrency can lengthen a large site's initial response, particularly when sources are unreachable. A profile can spend approximately 6.15 seconds in discovery waits, and each camera may need both profiles. At 128 cameras, four workers can therefore spend roughly 6.5 minutes checking unavailable profiles, before adding alias-registration time and other network delays. This is an estimate of the discovery path, rather than a guaranteed response timeout. Alias registration retains its existing gateway request behavior.

For video-only installations use the opt-out to avoid that discovery delay. Installations requiring microphones should complete initial provisioning before customer use and verify their camera/API response budgets. Updating discovery in the background would require handling pending audio capabilities and browser alias changes. This change preserves the existing awaited behavior.

## Verification

From `apps/web`, run `node qa/live-audio-cost.mjs` using the existing dependencies. It transpiles the actual TypeScript server module and replaces gateway fetches with fixtures. A 128-camera fixture verifies a peak of four temporary consumers, release of every consumer, concurrent-call coalescing, ten-minute cache reuse, low/high fallback and the video-only opt-out. It also checks recovery from a registration error. `npm run typecheck`, `npm run lint` and `npm test` cover the surrounding app.

These tests measure request scheduling and cleanup. They do not measure real-camera bandwidth, gateway CPU consumption or first-load latency on the installation network.
