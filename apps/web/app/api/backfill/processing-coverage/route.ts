import { readFile } from "node:fs/promises";
import path from "node:path";
import { NextResponse, type NextRequest } from "next/server";
import { authenticated } from "@/lib/session";
import { discoverCameras } from "@/lib/discovery";
import { listBackfillJobs, type BackfillJob } from "@/lib/backfill";
import { findDayRecordings, withNvrFinder } from "@/lib/nvr";
import { configuredTimeZone } from "@/lib/server-time-zone";
import {
  clampRanges, localEpoch, localInput, mergeRanges, rangeSeconds, subtractRanges, type NumericRange,
} from "@/lib/processing-coverage";

export const dynamic = "force-dynamic";

type CoverageManifest = {
  files?: Array<{
    camera?: string;
    timeline?: Array<{ sourceStart?: string; sourceEnd?: string }>;
  }>;
};

type LiveLedger = {
  cameras?: Record<string, Array<{ start?: string; end?: string }>>;
};

const recordingCache = new Map<string, { expires: number; ranges: NumericRange[] }>();

function queueDirectory() {
  return process.env.BACKFILL_QUEUE_DIR || "/data/backfill";
}

async function jsonFile<T>(file: string): Promise<T | null> {
  try {
    return JSON.parse(await readFile(file, "utf8")) as T;
  } catch {
    return null;
  }
}

async function recordedRanges(channel: number, date: string, isToday: boolean) {
  const key = `${channel}:${date}`;
  const cached = recordingCache.get(key);
  if (cached && cached.expires > Date.now()) return cached.ranges;
  const recordings = await withNvrFinder(() => findDayRecordings(channel, date));
  const ranges = mergeRanges(recordings.map((recording) => ({
    start: localEpoch(recording.start, configuredTimeZone()),
    end: localEpoch(recording.end, configuredTimeZone()),
  })), 60);
  recordingCache.set(key, { expires: Date.now() + (isToday ? 60_000 : 15 * 60_000), ranges });
  return ranges;
}

function jobRange(job: BackfillJob) {
  return { start: localEpoch(job.start, configuredTimeZone()), end: localEpoch(job.end, configuredTimeZone()) };
}

function serialize(ranges: NumericRange[]) {
  return ranges.map((range) => ({
    start: localInput(range.start, configuredTimeZone()),
    end: localInput(range.end, configuredTimeZone()),
    seconds: Math.round(range.end - range.start),
  }));
}

export async function GET(request: NextRequest) {
  if (!authenticated(request)) return NextResponse.json({ error: "Authentication required" }, { status: 401 });
  const date = request.nextUrl.searchParams.get("date") || "";
  const thresholdMinutes = Number(request.nextUrl.searchParams.get("threshold") || 60);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date) || !Number.isFinite(thresholdMinutes) || thresholdMinutes < 15 || thresholdMinutes > 360) {
    return NextResponse.json({ error: "Choose a valid date and a gap threshold from 15 minutes to 6 hours" }, { status: 400 });
  }

  const now = Date.now() / 1000;
  const dayStart = localEpoch(`${date}T00:00:00`, configuredTimeZone());
  const dayEnd = dayStart + 86400;
  if (dayStart > now) return NextResponse.json({ error: "Processing coverage is only available for past dates" }, { status: 400 });
  const effectiveEnd = Math.min(dayEnd, now);
  const isToday = now < dayEnd && now >= dayStart;
  const requested = new Set((request.nextUrl.searchParams.get("cameras") || "").split(",").filter(Boolean));
  const discovered = await discoverCameras();
  const cameras = requested.size ? discovered.filter((camera) => requested.has(camera.id)) : discovered;
  if (!cameras.length) return NextResponse.json({ error: "No valid cameras selected" }, { status: 400 });

  const jobs = await listBackfillJobs();
  const relevantJobs = jobs.filter((job) => jobRange(job).end > dayStart && jobRange(job).start < effectiveEnd);
  const manifests = new Map<string, CoverageManifest>();
  await Promise.all(relevantJobs.filter((job) => job.status === "completed").map(async (job) => {
    const manifest = await jsonFile<CoverageManifest>(path.join(queueDirectory(), `${job.id}.coverage.json`));
    if (manifest) manifests.set(job.id, manifest);
  }));
  const liveLedger = await jsonFile<LiveLedger>(path.join(queueDirectory(), "live-coverage.json"));

  const rows = [];
  for (const camera of cameras) {
    const backfill: NumericRange[] = [];
    const active: Array<NumericRange & { status: "queued" | "running"; jobId: string }> = [];
    for (const job of relevantJobs.filter((item) => item.cameras.includes(camera.id))) {
      if (job.status === "pending" || job.status === "running") {
        active.push({ ...jobRange(job), status: job.status === "running" ? "running" : "queued", jobId: job.id });
        continue;
      }
      if (job.status !== "completed") continue;
      const timeline = manifests.get(job.id)?.files?.find((item) => item.camera === camera.id)?.timeline;
      if (timeline?.length) {
        backfill.push(...timeline.flatMap((item) => item.sourceStart && item.sourceEnd
          ? [{ start: localEpoch(item.sourceStart, configuredTimeZone()), end: localEpoch(item.sourceEnd, configuredTimeZone()) }]
          : []));
      } else if (job.archiveMode !== "motion") {
        // Old full-archive jobs predate per-segment manifests. Their bounded
        // requested interval is the strongest truthful coverage available.
        backfill.push(jobRange(job));
      }
    }

    const live = (liveLedger?.cameras?.[camera.id] || []).flatMap((range) =>
      range.start && range.end ? [{ start: localEpoch(range.start, configuredTimeZone()), end: localEpoch(range.end, configuredTimeZone()) }] : []);
    const liveRanges = clampRanges(mergeRanges(live, 150), dayStart, effectiveEnd);
    const backfillRanges = clampRanges(mergeRanges(backfill, 2), dayStart, effectiveEnd);
    const activeRanges = active.flatMap((range) => {
      const start = Math.max(dayStart, range.start);
      const end = Math.min(effectiveEnd, range.end);
      return end > start ? [{ ...range, start, end }] : [];
    });
    let available: NumericRange[] = [];
    let error: string | null = null;
    try {
      available = clampRanges(await recordedRanges(camera.channel, date, isToday), dayStart, effectiveEnd);
    } catch (cause) {
      error = cause instanceof Error ? cause.message : "NVR archive index unavailable";
    }
    const processed = mergeRanges([...liveRanges, ...backfillRanges], 2);
    const scheduled = mergeRanges(activeRanges, 2);
    // A few minutes of already-verified video should not fragment a practical
    // multi-hour recovery into many tiny jobs. Consolidate those islands and
    // return the largest safe request windows in chronological order.
    const gaps = mergeRanges(subtractRanges(available, [...processed, ...scheduled]), 5 * 60)
      .filter((range) => range.end - range.start >= thresholdMinutes * 60)
      .sort((left, right) => left.start - right.start);
    rows.push({
      camera: camera.id,
      available: serialize(available),
      live: serialize(liveRanges),
      backfill: serialize(backfillRanges),
      active: activeRanges.map((range) => ({ ...serialize([range])[0], status: range.status, jobId: range.jobId })),
      gaps: serialize(gaps),
      availableSeconds: Math.round(rangeSeconds(available)),
      processedSeconds: Math.round(rangeSeconds(processed)),
      error,
    });
  }

  return NextResponse.json({
    date,
    thresholdMinutes,
    trackingStartedAt: liveLedger ? (await jsonFile<{ createdAt?: string }>(path.join(queueDirectory(), "live-coverage.json")))?.createdAt || null : null,
    cameras: rows,
  });
}
