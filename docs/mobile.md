# CCTV Edge on phones

The web console can be added to the home screen on iPhone and Android. The same login protects live viewing, event evidence, playback and the system page. Camera credentials stay on the edge machine.

Open the site's HTTPS console address. On iPhone use Safari's Share menu and **Add to Home Screen**. On Android use the browser menu's **Install app** or **Add to Home screen**. The console also has an installation help button. Remote access requires the site's private network or Tailscale. Configure the HTTPS reverse proxy to reach only the authenticated web console, and set `APP_COOKIE_SECURE=true` when using HTTPS.

The manifest and four app icons are public installation metadata. Camera routes still require authentication. There is no service worker and no offline media cache. Live video and event evidence require a connection to the site. Logging out ends the app session.

## Lower bandwidth viewing

The initial live view uses SD. Switch to HD for closer inspection. The camera wall displays four selected cameras per page, including on a 16-camera site. Changing pages releases the previous videos. A player leaves its video source unloaded while it is outside the viewport or the document is hidden, and reconnects when visible again. A connection failure offers **Reconnect video**. Camera evidence and NVR recording continue independently of the browser.

Phone controls respect display safe areas and use larger touch targets. Input text uses 16px on narrow screens to avoid automatic input zoom in Safari. Navigation stays at the bottom. Event selection scrolls to its evidence on small screens. An offline message explains how to reconnect.

## Browser validation

Validated on 20 December 2026 using a local production build with isolated test credentials and mocked camera services. Chromium and Playwright WebKit 27.2 passed at iPhone 13 (390×844) and Pixel 7 (412×915) viewport sizes. Checks covered login, initial SD quality, 16-camera pagination, four-player limit, unavailable media, reconnect, horizontal overflow, disabled detection, offline messaging, installation help and JavaScript errors. WebKit additionally verified that all video elements are released when the camera wall scrolls out of view.

Type checking, lint, eight existing unit tests and the Next.js production build passed. The smoke script is `apps/web/qa/mobile-smoke.mjs`. Use a separate local instance with dummy credentials, since the script mocks camera discovery and deliberately switches the browser offline. It does not contact real cameras.

For a repeat run, install Playwright into a temporary tooling directory and install its WebKit browser. Set `TIME_ZONE=UTC` for the timed fixture. Start the app on port 3188 with a test `APP_USERNAME`, `APP_PASSWORD` and an `APP_SESSION_SECRET` of at least 32 characters. Run from `apps/web` with those same username and password variables.

```bash
npm install --prefix /tmp/cctv-mobile-qa playwright --no-audit --no-fund
/tmp/cctv-mobile-qa/node_modules/.bin/playwright install webkit
PLAYWRIGHT_MODULE=file:///tmp/cctv-mobile-qa/node_modules/playwright/index.mjs \
  node qa/mobile-smoke.mjs --webkit
```

`MOBILE_QA_ORIGIN` changes the test server address. `MOBILE_QA_OUTPUT` changes the screenshot and JSON result directory, which defaults to `/tmp/cctv-mobile-qa`. For Chromium, omit `--webkit`, install its browser or set `CHROME_EXECUTABLE` to a local Chrome binary.

This validation uses desktop browser engines with phone viewport and input emulation. Physical iPhone installation, physical Android installation, real camera codec playback and push notifications have not been validated by these tests. The home-screen web app has no native push notification integration.

## Reducing background work

The web dashboard suspends camera discovery, recording-index and event polling while hidden. It cancels pending fetches, ignores stale responses and refreshes once when visible again. It schedules the next request after a previous one settles. The view uses 60, 30 and 15 second intervals respectively. Past-day recording indexes refresh on visibility restoration without periodic requests. These changes do not stop recorder services.

The events route now checks clip and snapshot availability only for events in the requested date window, retaining second-rounded deduplication across midnight. The gap suggestion route uses event metadata without inspecting either media file. A simulated 30-day history with 200 events per day required 12,000 file checks before date filtering and 400 with a one-day window. The check returned identical selected events. The gap query made no media checks. JSON indexes are still read on each request. These counts measure file checks, not elapsed time.

From `apps/web`, run `npm test`, `node qa/backfill-cost.mjs` and `node qa/live-audio-cost.mjs`. See [audio discovery limits](live-audio-cost.md) for gateway concurrency. WebKit and Chromium also passed the phone-size mobile and live-player lifecycle suites on the local build with synthetic services.
