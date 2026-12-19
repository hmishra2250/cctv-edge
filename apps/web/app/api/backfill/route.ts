import { NextResponse, type NextRequest } from "next/server";
import { authenticated } from "@/lib/session";
import { createBackfillJob, listBackfillJobs } from "@/lib/backfill";
import { discoverCameras } from "@/lib/discovery";
import { configuredTimeZone } from "@/lib/server-time-zone";
import { zonedEpochMs } from "@/lib/time-zone";

export const dynamic = "force-dynamic";

const LOCAL_TIME = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?$/;

function instant(value: string) {
  return new Date(LOCAL_TIME.test(value) ? zonedEpochMs(value, configuredTimeZone()) : Number.NaN);
}

export async function GET(request: NextRequest) {
  if (!authenticated(request)) return NextResponse.json({ error: "Authentication required" }, { status: 401 });
  return NextResponse.json({ jobs: await listBackfillJobs() });
}

export async function POST(request: NextRequest) {
  if (!authenticated(request)) return NextResponse.json({ error: "Authentication required" }, { status: 401 });
  if (!process.env.NVR_HOST) return NextResponse.json({ error: "NVR backfill is not configured" }, { status: 503 });
  const body = await request.json().catch(() => null) as { mode?: unknown; cameras?: unknown; start?: unknown; end?: unknown } | null;
  const cameras = Array.isArray(body?.cameras) ? [...new Set(body.cameras.filter((item): item is string => typeof item === "string"))] : [];
  const start = typeof body?.start === "string" ? body.start : "";
  const end = typeof body?.end === "string" ? body.end : "";
  const available = new Set((await discoverCameras()).map((camera) => camera.id));
  const startTime = instant(start);
  const endTime = instant(end);
  const duration = endTime.getTime() - startTime.getTime();
  if (cameras.length === 0 || cameras.some((camera) => !available.has(camera)) || !LOCAL_TIME.test(start) || !LOCAL_TIME.test(end)
      || !Number.isFinite(duration) || duration <= 0 || duration > 24 * 60 * 60 * 1000 || endTime.getTime() > Date.now()) {
    return NextResponse.json({ error: "Choose valid cameras and a past interval of 24 hours or less" }, { status: 400 });
  }

  const normalizedStart = start.length === 16 ? `${start}:00` : start;
  const normalizedEnd = end.length === 16 ? `${end}:00` : end;
  const cameraKey = [...cameras].sort().join(",");
  const existing = (await listBackfillJobs()).find((job) =>
    (job.status === "pending" || job.status === "running")
    && job.start === normalizedStart && job.end === normalizedEnd
    && [...job.cameras].sort().join(",") === cameraKey);
  if (existing) return NextResponse.json({ job: existing, duplicate: true });

  const job = await createBackfillJob({
    mode: body?.mode === "suggested" ? "suggested" : "custom",
    cameras,
    start: normalizedStart,
    end: normalizedEnd,
  });
  return NextResponse.json({ job }, { status: 202 });
}
