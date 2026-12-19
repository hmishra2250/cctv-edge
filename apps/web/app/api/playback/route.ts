import { NextResponse, type NextRequest } from "next/server";
import { randomUUID } from "node:crypto";
import { spawn } from "node:child_process";
import { authenticated } from "@/lib/session";
import { discoveredCamera } from "@/lib/discovery";
import { browserAudioSource, registerStream, removeStream } from "@/lib/live-streams";
import { configuredTimeZone } from "@/lib/server-time-zone";
import { zonedDateTime, zonedEpochMs } from "@/lib/time-zone";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

type PlaybackSession = { stream: string; source: string };
const playbackSessions = new Map<string, PlaybackSession>();

function rtspTime(value: string) {
  const match = value.match(/^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2}):(\d{2})$/);
  return match ? match.slice(1).join("_") : null;
}

function addSeconds(value: string, seconds: number) {
  const timeZone = configuredTimeZone();
  return zonedDateTime(zonedEpochMs(value, timeZone) + seconds * 1000, timeZone);
}

function addHours(value: string, hours: number) {
  return addSeconds(value, hours * 60 * 60);
}

function probeAudioCodec(url: string) {
  return new Promise<string | undefined>((resolve) => {
    const child = spawn("ffprobe", [
      "-v", "error",
      "-rtsp_transport", "tcp",
      "-analyzeduration", "3000000",
      "-probesize", "2000000",
      "-select_streams", "a:0",
      "-show_entries", "stream=codec_name",
      "-of", "default=nw=1:nk=1",
      url,
    ], { stdio: ["ignore", "pipe", "ignore"] });
    let output = "";
    let finished = false;
    let timeout: ReturnType<typeof setTimeout> | undefined;
    const finish = (codec?: string) => {
      if (finished) return;
      finished = true;
      if (timeout) clearTimeout(timeout);
      resolve(codec);
    };
    child.stdout.on("data", (chunk: Buffer) => {
      if (output.length < 128) output += chunk.toString();
    });
    child.once("error", () => finish());
    child.once("close", () => {
      const codec = output.trim().split(/\s+/)[0]?.toUpperCase();
      finish(codec || undefined);
    });
    timeout = setTimeout(() => {
      child.kill("SIGKILL");
      finish();
    }, 8_000);
  });
}

function retireSession(gateway: string, session?: PlaybackSession) {
  if (!session) return;
  const timer = setTimeout(() => {
    void Promise.all([
      removeStream(gateway, session.stream),
      removeStream(gateway, session.source),
    ]);
  }, 20_000);
  timer.unref();
}

export async function POST(request: NextRequest) {
  if (!authenticated(request)) return NextResponse.json({ error: "Authentication required" }, { status: 401 });
  const body = await request.json().catch(() => null) as { camera?: string; start?: string; quality?: string } | null;
  const camera = await discoveredCamera(body?.camera || "");
  const start = body?.start ? rtspTime(body.start) : null;
  const quality = body?.quality === "low" ? "low" : "high";
  const host = process.env.NVR_HOST;
  const username = process.env.NVR_USERNAME || process.env.CCTV_USERNAME;
  const password = process.env.NVR_PASSWORD || process.env.CCTV_PASSWORD;
  const gateway = process.env.GO2RTC_INTERNAL_URL;
  if (!camera || !start || !body?.start) return NextResponse.json({ error: "Invalid playback request" }, { status: 400 });
  if (process.env.GATEWAY_READ_ONLY === "true" || !host || !username || !password || !gateway) return NextResponse.json({ error: "Playback is not configured" }, { status: 503 });

  const endText = addHours(body.start, 6);
  const end = rtspTime(endText);
  const probeEnd = rtspTime(addSeconds(body.start, 30));
  const auth = `${encodeURIComponent(username)}:${encodeURIComponent(password)}`;
  const playback = `rtsp://${auth}@${host}:554/cam/playback?channel=${camera.channel}&subtype=0&starttime=${start}&endtime=${end}`;
  const playbackProbe = `rtsp://${auth}@${host}:554/cam/playback?channel=${camera.channel}&subtype=0&starttime=${start}&endtime=${probeEnd}`;
  const width = quality === "high" ? 1280 : 640;
  // A unique stream is essential when seeking. Replacing a named go2rtc
  // stream while its iframe is still consuming it leaves the old producer
  // attached, which made playback appear stuck and could retain a stale
  // video-only/audio capability from the previous timestamp.
  const sessionId = `${Date.now().toString(36)}_${randomUUID().slice(0, 8)}`;
  const stream = `playback_${camera.id}_${sessionId}`;
  const sourceStream = `${stream}_src`;

  try {
    // Inspect the bounded NVR URL itself instead of its current SDP. The NVR
    // advertises today's encoder settings even for older video-only files, so
    // SDP inspection alone can enable a mute control for a track with no
    // recorded packets. ffprobe is already present in the edge image.
    const audioCodec = await probeAudioCodec(playbackProbe);
    await registerStream(gateway, sourceStream, [playback]);
    await registerStream(gateway, stream, [
      `ffmpeg:${sourceStream}#video=h264#width=${width}`,
      ...(audioCodec ? [browserAudioSource(sourceStream)] : []),
    ]);
    retireSession(gateway, playbackSessions.get(camera.id));
    playbackSessions.set(camera.id, { stream, source: sourceStream });
    return NextResponse.json({ stream, start: body.start, end: endText, quality, audio: Boolean(audioCodec), audioCodec });
  } catch (error) {
    console.error("Playback session failed", error instanceof Error ? error.message : error);
    return NextResponse.json({ error: "Playback could not be started" }, { status: 502 });
  }
}
