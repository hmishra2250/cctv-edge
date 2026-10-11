import { spawn } from "node:child_process";
import { NextResponse, type NextRequest } from "next/server";
import { authenticated } from "@/lib/session";
import { discoveredCamera } from "@/lib/discovery";
import { configuredTimeZone } from "@/lib/server-time-zone";
import { zonedDateTime, zonedEpochMs } from "@/lib/time-zone";

export const dynamic = "force-dynamic";

const cache = new Map<string, { expires: number; image: Promise<ArrayBuffer> }>();
let previewQueue: Promise<void> = Promise.resolve();
const MAX_IMAGE_BYTES = 2 * 1024 * 1024;

function timestamp(date: string, seconds: number) {
  const hour = Math.floor(seconds / 3600);
  const minute = Math.floor((seconds % 3600) / 60);
  const second = seconds % 60;
  return `${date.replaceAll("-", "_")}_${String(hour).padStart(2, "0")}_${String(minute).padStart(2, "0")}_${String(second).padStart(2, "0")}`;
}

function afterFiveMinutes(date: string, seconds: number) {
  const timeZone = configuredTimeZone();
  const instant = zonedEpochMs(`${date}T00:00:00`, timeZone) + (seconds + 300) * 1000;
  return zonedDateTime(instant, timeZone).replaceAll("-", "_").replace(" ", "_").replaceAll(":", "_");
}

function serialized<T>(operation: () => Promise<T>) {
  // A timeline hover must not fan out into concurrent playback sessions on a
  // small edge host or on firmware that exposes few playback connections.
  const result = previewQueue.then(operation, operation);
  previewQueue = result.then(() => undefined, () => undefined);
  return result;
}

function extractPreview(source: string) {
  return new Promise<ArrayBuffer>((resolve, reject) => {
    const process = spawn("ffmpeg", [
      "-hide_banner", "-loglevel", "error", "-rtsp_transport", "tcp",
      "-i", source,
      // NVR playback often starts before its first usable keyframe. Waiting
      // for decoded frames prevents the grey first-frame snapshots returned
      // by go2rtc's snapshot endpoint for this firmware.
      "-vf", "select=gte(n\\,50),scale=320:-2",
      "-frames:v", "1", "-q:v", "4", "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1",
    ], { stdio: ["ignore", "pipe", "ignore"] });
    const chunks: Buffer[] = [];
    let bytes = 0;
    let settled = false;

    const finish = (error?: Error) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      if (error) reject(error);
      else {
        const image = Buffer.concat(chunks);
        const validJpeg = image.length > 4 && image[0] === 0xff && image[1] === 0xd8 && image.at(-2) === 0xff && image.at(-1) === 0xd9;
        if (!validJpeg) reject(new Error("ffmpeg did not return a JPEG frame"));
        else resolve(image.buffer.slice(image.byteOffset, image.byteOffset + image.byteLength));
      }
    };

    const timer = setTimeout(() => {
      process.kill("SIGKILL");
      finish(new Error("ffmpeg preview timed out"));
    }, 15_000);

    process.stdout.on("data", (chunk: Buffer) => {
      bytes += chunk.length;
      if (bytes > MAX_IMAGE_BYTES) {
        process.kill("SIGKILL");
        finish(new Error("ffmpeg preview exceeded the image limit"));
      } else chunks.push(Buffer.from(chunk));
    });
    process.on("error", () => finish(new Error("ffmpeg preview could not start")));
    process.on("close", (code) => finish(code === 0 ? undefined : new Error(`ffmpeg preview failed (${code ?? "signal"})`)));
  });
}

async function createPreview(camera: Awaited<ReturnType<typeof discoveredCamera>>, date: string, seconds: number) {
  const host = process.env.NVR_HOST;
  const username = process.env.NVR_USERNAME || process.env.CCTV_USERNAME;
  const password = process.env.NVR_PASSWORD || process.env.CCTV_PASSWORD;
  if (!camera || !host || !username || !password) throw new Error("Preview is not configured");

  const auth = `${encodeURIComponent(username)}:${encodeURIComponent(password)}`;
  const playback = `rtsp://${auth}@${host}:554/cam/playback?channel=${camera.channel}&subtype=0&starttime=${timestamp(date, seconds)}&endtime=${afterFiveMinutes(date, seconds)}`;
  return extractPreview(playback);
}

export async function GET(request: NextRequest) {
  if (!authenticated(request)) return NextResponse.json({ error: "Authentication required" }, { status: 401 });
  const camera = await discoveredCamera(request.nextUrl.searchParams.get("camera") || "");
  const date = request.nextUrl.searchParams.get("date") || "";
  const rawSeconds = Number(request.nextUrl.searchParams.get("seconds"));
  if (!camera || !/^\d{4}-\d{2}-\d{2}$/.test(date) || !Number.isFinite(rawSeconds) || rawSeconds < 0 || rawSeconds >= 86400) {
    return NextResponse.json({ error: "Invalid preview request" }, { status: 400 });
  }

  // Ten-second buckets make slow pointer movement reuse thumbnails instead of
  // continually opening new NVR playback sessions.
  const seconds = Math.floor(rawSeconds / 10) * 10;
  const key = `${camera.id}:${date}:${seconds}`;
  const existing = cache.get(key);
  if (existing && existing.expires > Date.now()) {
    try {
      return new NextResponse(await existing.image, { headers: { "content-type": "image/jpeg", "cache-control": "private, max-age=300" } });
    } catch {
      cache.delete(key);
    }
  }

  const image = serialized(() => createPreview(camera, date, seconds));
  cache.set(key, { expires: Date.now() + 5 * 60_000, image });
  while (cache.size > 160) cache.delete(cache.keys().next().value as string);

  try {
    return new NextResponse(await image, { headers: { "content-type": "image/jpeg", "cache-control": "private, max-age=300" } });
  } catch (error) {
    cache.delete(key);
    console.error("Timeline preview failed", error instanceof Error ? error.message : error);
    return NextResponse.json({ error: "Preview is unavailable" }, { status: 502 });
  }
}
