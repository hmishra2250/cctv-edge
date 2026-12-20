import { NextResponse, type NextRequest } from "next/server";
import { authenticated } from "@/lib/session";
import { discoverCameras } from "@/lib/discovery";
import { findDayRecordings, withNvrFinder } from "@/lib/nvr";
import { listBackfillEvents } from "@/lib/backfill";
import { configuredTimeZone } from "@/lib/server-time-zone";
import { zonedEpochMs } from "@/lib/time-zone";

export const dynamic = "force-dynamic";

type FrigateEvent = { camera?: string; start_time?: number; end_time?: number | null };
type Gap = { camera: string; start: string; end: string; motionSegments: number };

function localEpoch(value: string) {
  return zonedEpochMs(value, configuredTimeZone()) / 1000;
}

function compact(camera: string, ranges: Array<{ start: string; end: string }>) {
  const merged: Gap[] = [];
  for (const range of ranges.sort((left, right) => left.start.localeCompare(right.start))) {
    const previous = merged.at(-1);
    if (previous && localEpoch(range.start) <= localEpoch(previous.end) + 60) {
      if (range.end > previous.end) previous.end = range.end;
      previous.motionSegments += 1;
    } else merged.push({ camera, start: range.start, end: range.end, motionSegments: 1 });
  }
  return merged;
}

export async function GET(request: NextRequest) {
  if (!authenticated(request)) return NextResponse.json({ error: "Authentication required" }, { status: 401 });
  const date = request.nextUrl.searchParams.get("date") || "";
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) return NextResponse.json({ error: "Invalid date" }, { status: 400 });
  const available = await discoverCameras();
  const requested = new Set((request.nextUrl.searchParams.get("cameras") || "").split(",").filter(Boolean));
  const cameras = requested.size > 0 ? available.filter((camera) => requested.has(camera.id)) : available;
  if (cameras.length === 0) return NextResponse.json({ error: "No valid cameras selected" }, { status: 400 });

  const dayStart = localEpoch(`${date}T00:00:00`);
  const dayEnd = dayStart + 86400;
  let aiEvents: FrigateEvent[] = (await listBackfillEvents({ checkMedia: false })).map((event) => ({ camera: event.camera, start_time: event.startTime, end_time: event.endTime }));
  const origin = process.env.FRIGATE_INTERNAL_URL;
  if (origin) {
    try {
      const response = await fetch(`${origin.replace(/\/$/, "")}/api/events?after=${dayStart}&before=${dayEnd}&limit=5000&include_thumbnails=0`, { cache: "no-store", signal: AbortSignal.timeout(5000) });
      if (response.ok) aiEvents.push(...await response.json() as FrigateEvent[]);
    } catch {
      // A missing AI index makes every NVR motion interval a valid suggestion.
    }
  }

  try {
    const gaps: Gap[] = [];
    for (const camera of cameras) {
      const recordings = await withNvrFinder(() => findDayRecordings(camera.channel, date));
      const events = aiEvents.filter((event) => event.camera === camera.id && typeof event.start_time === "number");
      const missing = recordings.filter((recording) => recording.kind === "event").filter((recording) => {
        const start = localEpoch(recording.start) - 15;
        const end = localEpoch(recording.end) + 15;
        return !events.some((event) => (event.end_time || event.start_time || 0) >= start && (event.start_time || 0) <= end);
      }).map((recording) => ({ start: recording.start.replace(" ", "T"), end: recording.end.replace(" ", "T") }));
      gaps.push(...compact(camera.id, missing));
    }
    return NextResponse.json({ date, gaps: gaps.slice(0, 250), truncated: gaps.length > 250 });
  } catch (error) {
    console.error("Backfill gap scan failed", error instanceof Error ? error.message : error);
    return NextResponse.json({ error: "The NVR gap scan is unavailable" }, { status: 502 });
  }
}
