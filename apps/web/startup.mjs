import { spawn } from "node:child_process";
import { mkdir, readFile, rename, writeFile } from "node:fs/promises";
import path from "node:path";
import { randomUUID } from "node:crypto";

const child = spawn(process.execPath, ["server.js"], {
  stdio: "inherit",
  env: { ...process.env, HOSTNAME: "0.0.0.0" },
});
const origin = "http://127.0.0.1:3000";

const wait = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds));

async function discoverAtStartup() {
  let lastError;
  for (let attempt = 1; attempt <= 8; attempt += 1) {
    try {
      const form = new URLSearchParams({
        username: process.env.APP_USERNAME || "",
        password: process.env.APP_PASSWORD || "",
        next: "/",
      });
      const login = await fetch(`${origin}/api/auth/login`, {
        method: "POST",
        body: form,
        redirect: "manual",
        signal: AbortSignal.timeout(5_000),
      });
      const cookie = login.headers.get("set-cookie")?.split(";", 1)[0];
      if (!cookie) throw new Error(`internal login returned ${login.status}`);
      const response = await fetch(`${origin}/api/cameras?refresh=1`, {
        headers: { cookie },
        cache: "no-store",
        signal: AbortSignal.timeout(25_000),
      });
      if (!response.ok) throw new Error(`camera discovery returned ${response.status}`);
      const data = await response.json();
      const cameras = Array.isArray(data.cameras) ? data.cameras : [];
      const audioCount = cameras.filter((camera) => camera.audio?.live).length;
      if (cameras.length === 0) throw new Error("camera discovery returned no cameras");
      console.info(`Automatic stream discovery ready: ${cameras.length} cameras, ${audioCount} live audio feed${audioCount === 1 ? "" : "s"}`);
      return;
    } catch (error) {
      lastError = error;
      if (attempt < 8) await wait(2_000);
    }
  }
  console.error("Automatic stream discovery did not become ready during startup", lastError instanceof Error ? lastError.message : lastError);
}

void discoverAtStartup();

const coverageDirectory = process.env.BACKFILL_QUEUE_DIR || "/data/backfill";
const coverageFile = path.join(coverageDirectory, "live-coverage.json");

async function recordDetectorHeartbeat() {
  const frigate = process.env.FRIGATE_INTERNAL_URL?.replace(/\/$/, "");
  if (!frigate) return;
  try {
    const response = await fetch(`${frigate}/api/stats`, { cache: "no-store", signal: AbortSignal.timeout(5_000) });
    if (!response.ok) throw new Error(`Frigate returned ${response.status}`);
    const stats = await response.json();
    const now = new Date();
    const end = now.toISOString();
    const start = new Date(now.getTime() - 75_000).toISOString();
    let ledger = { createdAt: end, updatedAt: end, cameras: {} };
    try {
      const saved = JSON.parse(await readFile(coverageFile, "utf8"));
      if (saved && typeof saved === "object" && saved.cameras && typeof saved.cameras === "object") ledger = saved;
    } catch {
      // The first healthy observation creates the durable ledger.
    }
    for (const [camera, details] of Object.entries(stats.cameras || {})) {
      if (!details?.detection_enabled || !(details.camera_fps > 0) || !(details.process_fps > 0)) continue;
      const ranges = Array.isArray(ledger.cameras[camera]) ? ledger.cameras[camera] : [];
      const previous = ranges.at(-1);
      if (previous?.end && Date.parse(start) - Date.parse(previous.end) <= 150_000) previous.end = end;
      else ranges.push({ start, end });
      ledger.cameras[camera] = ranges;
    }
    ledger.updatedAt = end;
    await mkdir(coverageDirectory, { recursive: true });
    const temporary = path.join(coverageDirectory, `.live-coverage.${randomUUID()}.tmp`);
    await writeFile(temporary, JSON.stringify(ledger, null, 2) + "\n", { mode: 0o666 });
    await rename(temporary, coverageFile);
  } catch (error) {
    console.warn("Detector coverage heartbeat was not recorded", error instanceof Error ? error.message : error);
  }
}

void recordDetectorHeartbeat();
const coverageTimer = setInterval(() => void recordDetectorHeartbeat(), 60_000);

for (const signal of ["SIGTERM", "SIGINT"]) {
  process.on(signal, () => {
    clearInterval(coverageTimer);
    child.kill(signal);
  });
}
child.on("exit", (code, signal) => {
  process.exit(signal ? 0 : code ?? 1);
});
