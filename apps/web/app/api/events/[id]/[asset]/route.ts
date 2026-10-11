import { NextResponse, type NextRequest } from "next/server";
import { createReadStream } from "node:fs";
import { chmod, mkdir, stat, writeFile } from "node:fs/promises";
import { Readable } from "node:stream";
import path from "node:path";
import { authenticated } from "@/lib/session";

export const dynamic = "force-dynamic";

const assets = {
  thumbnail: (id: string) => `/api/events/${encodeURIComponent(id)}/thumbnail.webp`,
  snapshot: (id: string) => `/api/events/${encodeURIComponent(id)}/snapshot.jpg`,
  clean: (id: string) => `/api/events/${encodeURIComponent(id)}/snapshot-clean.webp`,
  clip: (id: string) => `/api/events/${encodeURIComponent(id)}/clip.mp4`,
  preview: (id: string) => `/api/events/${encodeURIComponent(id)}/preview.gif`,
} as const;

const localAssets = {
  thumbnail: { file: "thumbnail.webp", contentType: "image/webp" },
  snapshot: { file: "snapshot.jpg", contentType: "image/jpeg" },
  clean: { file: "snapshot.jpg", contentType: "image/jpeg" },
  clip: { file: "clip.mp4", contentType: "video/mp4" },
} as const;

async function requestPlayableEvidence(id: string) {
  const requests = path.join(process.env.BACKFILL_QUEUE_DIR || "/data/backfill", "evidence-requests");
  try {
    await mkdir(requests, { recursive: true });
    await chmod(requests, 0o777);
    await writeFile(path.join(requests, `${id}.json`), JSON.stringify({ id, requestedAt: new Date().toISOString() }) + "\n", { mode: 0o666 });
  } catch {
    // The upstream clip remains available even if the optional host exporter
    // is not installed. Do not turn a queue filesystem issue into a 5xx.
  }
}

async function localEvidenceAsset(request: NextRequest, id: string, asset: string) {
  if (!(asset in localAssets)) return null;
  const definition = localAssets[asset as keyof typeof localAssets];
  const target = path.join(process.env.BACKFILL_QUEUE_DIR || "/data/backfill", "media", id, definition.file);
  let info: Awaited<ReturnType<typeof stat>>;
  try {
    info = await stat(target);
  } catch {
    // Live Frigate events are gradually promoted into the local HD evidence
    // cache. Until then, continue to the authenticated upstream asset rather
    // than turning a cache miss into a false 404.
    return null;
  }
  try {
    const headers = new Headers({
      "content-type": definition.contentType,
      "accept-ranges": "bytes",
      "cache-control": asset === "clip" ? "private, no-store" : "private, max-age=300",
    });
    const range = request.headers.get("range")?.match(/^bytes=(\d*)-(\d*)$/);
    let start = 0;
    let end = info.size - 1;
    if (range) {
      start = range[1] ? Number(range[1]) : Math.max(0, info.size - Number(range[2] || 0));
      end = range[2] && range[1] ? Math.min(info.size - 1, Number(range[2])) : end;
      if (!Number.isFinite(start) || !Number.isFinite(end) || start < 0 || start > end || start >= info.size) {
        return new Response(null, { status: 416, headers: { "content-range": `bytes */${info.size}` } });
      }
      headers.set("content-range", `bytes ${start}-${end}/${info.size}`);
    }
    headers.set("content-length", String(end - start + 1));
    const stream = Readable.toWeb(createReadStream(target, { start, end })) as ReadableStream<Uint8Array>;
    return new Response(stream, { status: range ? 206 : 200, headers });
  } catch {
    return NextResponse.json({ error: "Event evidence could not be read" }, { status: 500 });
  }
}

export async function GET(request: NextRequest, { params }: { params: Promise<{ id: string; asset: string }> }) {
  if (!authenticated(request)) return NextResponse.json({ error: "Authentication required" }, { status: 401 });
  const { id, asset } = await params;
  if (!/^[a-zA-Z0-9_.-]+$/.test(id) || !(asset in assets)) return NextResponse.json({ error: "Unknown event media" }, { status: 404 });
  const local = await localEvidenceAsset(request, id, asset);
  if (local) return local;
  const origin = process.env.FRIGATE_INTERNAL_URL?.replace(/\/$/, "");
  if (!origin) return NextResponse.json({ error: "Event service is not configured" }, { status: 503 });
  if (asset === "clip") await requestPlayableEvidence(id);

  const upstreamPath = assets[asset as keyof typeof assets](id);
  const headers = new Headers();
  const range = request.headers.get("range");
  if (range) headers.set("range", range);

  try {
    let response = await fetch(`${origin}${upstreamPath}`, { headers, cache: "no-store", signal: request.signal });
    // clean_copy was enabled after the first events were captured. Preserve a
    // useful full event still for older events instead of returning a broken
    // image while their high-resolution NVR evidence is being generated.
    if (asset === "clean" && !response.ok) {
      response = await fetch(`${origin}${assets.snapshot(id)}`, { headers, cache: "no-store", signal: request.signal });
    }
    const responseHeaders = new Headers();
    for (const name of ["content-type", "content-length", "content-range", "accept-ranges"]) {
      const value = response.headers.get(name);
      if (value) responseHeaders.set(name, value);
    }
    responseHeaders.set("cache-control", asset === "clip" ? "private, no-store" : "private, max-age=60");
    return new Response(response.body, { status: response.status, headers: responseHeaders });
  } catch {
    return NextResponse.json({ error: "Event media is unavailable" }, { status: 502 });
  }
}
