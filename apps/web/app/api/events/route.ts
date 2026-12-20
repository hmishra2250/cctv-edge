import { NextResponse, type NextRequest } from "next/server";
import { authenticated } from "@/lib/session";
import { listBackfillEvents, listPlayableEvidenceIds } from "@/lib/backfill";
import { configuredTimeZone } from "@/lib/server-time-zone";
import { zonedEpochMs } from "@/lib/time-zone";

export const dynamic = "force-dynamic";

type FrigateEvent = {
  id?: string;
  camera?: string;
  label?: string;
  start_time?: number;
  end_time?: number | null;
  top_score?: number;
  score?: number;
  sub_label?: string | null;
  has_clip?: boolean;
  has_snapshot?: boolean;
  zones?: string[];
  false_positive?: boolean;
  data?: { score?: number; description?: string };
};

function normalizeEvent(event: FrigateEvent) {
  const startTime = typeof event.start_time === "number" ? event.start_time : 0;
  if (!event.id || !event.camera || !event.label || startTime <= 0) return null;
  return {
    id: event.id,
    camera: event.camera,
    label: event.label,
    startTime,
    endTime: typeof event.end_time === "number" ? event.end_time : null,
    score: typeof event.top_score === "number" ? event.top_score : typeof event.score === "number" ? event.score : typeof event.data?.score === "number" ? event.data.score : null,
    falsePositive: event.false_positive === true,
    subLabel: event.sub_label || null,
    hasClip: event.has_clip === true,
    hasSnapshot: event.has_snapshot === true,
    zones: Array.isArray(event.zones) ? event.zones.filter(zone => typeof zone === "string") : [],
    description: typeof event.data?.description === "string" ? event.data.description : null,
  };
}

export async function GET(request: NextRequest) {
  if (!authenticated(request)) return NextResponse.json({ error: "Authentication required" }, { status: 401 });
  const date = request.nextUrl.searchParams.get("date") || "";
  if (date && !/^\d{4}-\d{2}-\d{2}$/.test(date)) return NextResponse.json({ error: "Invalid date" }, { status: 400 });
  const after = date ? zonedEpochMs(`${date}T00:00:00`, configuredTimeZone()) / 1000 : 0;
  const before = date ? after + 86400 : Number.POSITIVE_INFINITY;
  const backfill = await listBackfillEvents({ after, before });
  const origin = process.env.FRIGATE_INTERNAL_URL;
  if (!origin) return NextResponse.json({ source: backfill.length ? "backfill" : "disabled", events: backfill, truncated: false });
  try {
    const query = new URLSearchParams({ limit: "5000", include_thumbnails: "0" });
    if (date) {
      query.set("after", String(after));
      query.set("before", String(before));
    }
    const response = await fetch(`${origin.replace(/\/$/, "")}/api/events?${query}`, { cache: "no-store", signal: AbortSignal.timeout(8000) });
    if (!response.ok) throw new Error(`Frigate returned ${response.status}`);
    const raw = await response.json();
    const normalized = Array.isArray(raw) ? raw.flatMap((event) => normalizeEvent(event) || []) : [];
    // Frigate's has_clip flag means source media exists, not that this browser
    // can decode it. CP Plus records HEVC, so expose hasClip only after the
    // evidence cache contains the browser-safe H.264 derivative.
    const playable = await listPlayableEvidenceIds(normalized.filter(event => event.hasClip).map((event) => event.id));
    const live = normalized.map((event) => ({ ...event, hasClip: event.hasClip && playable.has(event.id) }));
    const events = [...live, ...backfill].sort((left, right) => right.startTime - left.startTime).slice(0, 5000);
    return NextResponse.json({ source: backfill.length ? "frigate+backfill" : "frigate", events, truncated: raw.length >= 5000 || live.length + backfill.length > 5000 });
  } catch (error) {
    console.error("Frigate event request failed", error instanceof Error ? error.message : error);
    return NextResponse.json({ source: backfill.length ? "backfill" : "frigate", degraded: true, events: backfill, truncated: false });
  }
}
