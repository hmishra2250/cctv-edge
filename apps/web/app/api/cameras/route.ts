import { NextResponse, type NextRequest } from "next/server";
import { authenticated } from "@/lib/session";
import { discoverCameras } from "@/lib/discovery";
import { provisionLiveStreams } from "@/lib/live-streams";

export const dynamic = "force-dynamic";

export async function GET(request: NextRequest) {
  if (!authenticated(request)) return NextResponse.json({ error: "Authentication required" }, { status: 401 });
  const discovered = await discoverCameras(request.nextUrl.searchParams.get("refresh") === "1");
  const cameras = await provisionLiveStreams(discovered).catch((error) => {
    console.error("Live stream provisioning failed", error instanceof Error ? error.message : error);
    return discovered;
  });
  const labels = cameras.map(({ id, name, channel, audio, location, model }) =>
    ({ id, name, channel, audio, location, model }));
  return NextResponse.json({ source: process.env.NVR_HOST ? "nvr" : "configured", cameras: labels });
}
