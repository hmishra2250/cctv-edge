import { siteWifi } from "@/lib/site-wifi";
import { NextResponse, type NextRequest } from "next/server";
import { authenticated } from "@/lib/session";
import { discoveredCamera } from "@/lib/discovery";

export const dynamic = "force-dynamic";

export async function GET(request: NextRequest, { params }: { params: Promise<{ camera: string; path: string[] }> }) {
  if (!authenticated(request)) return NextResponse.json({ error: "Authentication required" }, { status: 401 });
  const { camera, path } = await params;
  const route = path.join("/");
  const stream = request.nextUrl.searchParams.get("src");
  const allowedStreams = new Set([`${camera}_high`, `${camera}_low`]);
  const isPlaybackStream = stream?.startsWith(`playback_${camera}_`) && /^[a-zA-Z0-9_-]+$/.test(stream);
  if (!await discoveredCamera(camera) || route !== "api/stream.mp4" || !stream || (!allowedStreams.has(stream) && !isPlaybackStream)) {
    return NextResponse.json({ error: "Unknown stream" }, { status: 404 });
  }
  const wifi = await siteWifi();
  if (wifi === "mismatch" || wifi === "unconfirmed") {
    return NextResponse.json({ error: "Camera network unavailable", wifi }, { status: 503 });
  }
  const base = process.env.GO2RTC_INTERNAL_URL;
  if (!base) return NextResponse.json({ error: "Camera gateway is not configured", mode: "fixture" }, { status: 503 });
  const upstream = new URL(`${base.replace(/\/$/, "")}/api/stream.mp4`);
  upstream.search = new URLSearchParams({ src: stream, mp4: "all" }).toString();
  try {
    const forwardedHeaders = new Headers();
    for (const name of ["accept", "range", "user-agent"]) {
      const value = request.headers.get(name);
      if (value) forwardedHeaders.set(name, value);
    }
    // A live response intentionally stays open. A fixed response timeout used
    // to terminate every camera after 15 seconds; instead, follow the browser
    // connection lifecycle and let disconnects cancel the upstream stream.
    const response = await fetch(upstream, { cache: "no-store", headers: forwardedHeaders, signal: request.signal });
    const headers = new Headers();
    for (const name of ["content-type", "content-length", "accept-ranges", "content-range"]) {
      const value = response.headers.get(name);
      if (value) headers.set(name, value);
    }
    headers.set("cache-control", "private, no-store");
    return new Response(response.body, { status: response.status, headers });
  } catch (error) {
    console.error("Camera gateway proxy failed", { camera, path: path.join("/"), error });
    return NextResponse.json({ error: "Camera gateway unavailable" }, { status: 502 });
  }
}
