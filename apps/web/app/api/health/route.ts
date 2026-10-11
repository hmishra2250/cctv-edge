import { NextResponse, type NextRequest } from "next/server";
import { authenticated } from "@/lib/session";

export async function GET(request: NextRequest) {
  if (!authenticated(request)) return NextResponse.json({ error: "Authentication required" }, { status: 401 });
  const go2rtc = process.env.GO2RTC_INTERNAL_URL;
  if (!go2rtc) return NextResponse.json({ mode: "fixture", media: "not connected" });
  try {
    const response = await fetch(`${go2rtc.replace(/\/$/, "")}/api/streams`, { cache: "no-store", signal: AbortSignal.timeout(3000) });
    return NextResponse.json({ mode: response.ok ? "edge" : "degraded", media: response.ok ? "connected" : "unavailable" });
  } catch {
    return NextResponse.json({ mode: "degraded", media: "unavailable" });
  }
}
