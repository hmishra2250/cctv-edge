import { NextResponse, type NextRequest } from "next/server";
import { authenticated } from "@/lib/session";
import { earliestRecording, findDayRecordings, withNvrFinder } from "@/lib/nvr";
import { discoveredCamera } from "@/lib/discovery";
import { configuredTimeZone } from "@/lib/server-time-zone";
import { zonedDate } from "@/lib/time-zone";

export const dynamic = "force-dynamic";

type IndexResult = Awaited<ReturnType<typeof findDayRecordings>>;
const indexCache = new Map<string, { expires: number; value: Promise<{ recordings: IndexResult; earliest: string | null }> }>();

function recordingIndex(channel: number, date: string) {
  const key = `${channel}:${date}`;
  const cached = indexCache.get(key);
  if (cached && cached.expires > Date.now()) return cached.value;

  // Limit retained day indexes on small hosts, even when browsing years of history.
  for (const [oldKey, item] of indexCache) if (item.expires <= Date.now()) indexCache.delete(oldKey);
  if (indexCache.size >= 32) {
    const oldest = indexCache.keys().next().value;
    if (oldest !== undefined) indexCache.delete(oldest);
  }
  const value = withNvrFinder(async () => ({
    recordings: await findDayRecordings(channel, date),
    earliest: await earliestRecording(channel).catch(() => null),
  }));
  const today = zonedDate(Date.now(), configuredTimeZone());
  indexCache.set(key, { expires: Date.now() + (date === today ? 10_000 : 5 * 60_000), value });
  value.catch(() => {
    if (indexCache.get(key)?.value === value) indexCache.delete(key);
  });
  return value;
}

export async function GET(request: NextRequest) {
  if (!authenticated(request)) return NextResponse.json({ error: "Authentication required" }, { status: 401 });
  const camera = await discoveredCamera(request.nextUrl.searchParams.get("camera") || "");
  const date = request.nextUrl.searchParams.get("date") || "";
  if (!camera || !/^\d{4}-\d{2}-\d{2}$/.test(date)) {
    return NextResponse.json({ error: "Invalid camera or date" }, { status: 400 });
  }

  if (!process.env.NVR_HOST) return NextResponse.json({ camera: camera.id, date, earliest: null, recordings: [] });
  try {
    const { recordings, earliest } = await recordingIndex(camera.channel, date);
    return NextResponse.json({ camera: camera.id, date, earliest, recordings });
  } catch (error) {
    console.error("Recording index failed", error instanceof Error ? error.message : error);
    return NextResponse.json({ error: "Recording index is unavailable" }, { status: 502 });
  }
}
