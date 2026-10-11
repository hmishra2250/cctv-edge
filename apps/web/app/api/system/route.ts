import { NextResponse, type NextRequest } from "next/server";
import { authenticated } from "@/lib/session";

export const dynamic = "force-dynamic";

type CameraStats = {
  camera_fps?: number;
  process_fps?: number;
  skipped_fps?: number;
  detection_fps?: number;
  detection_enabled?: boolean;
};

type FrigateStats = {
  cameras?: Record<string, CameraStats>;
  detectors?: Record<string, { inference_speed?: number }>;
  detection_fps?: number;
  service?: {
    uptime?: number;
    version?: string;
    storage?: Record<string, { total?: number; used?: number; free?: number }>;
  };
};

export async function GET(request: NextRequest) {
  if (!authenticated(request)) return NextResponse.json({ error: "Authentication required" }, { status: 401 });
  const origin = process.env.FRIGATE_INTERNAL_URL?.replace(/\/$/, "");
  if (!origin) return NextResponse.json({ status: "disabled", cameras: [], detectors: [] });

  try {
    const response = await fetch(`${origin}/api/stats`, { cache: "no-store", signal: AbortSignal.timeout(4000) });
    if (!response.ok) throw new Error(`Frigate returned ${response.status}`);
    const stats = await response.json() as FrigateStats;
    const cameras = Object.entries(stats.cameras || {}).map(([id, camera]) => ({
      id,
      cameraFps: camera.camera_fps || 0,
      processFps: camera.process_fps || 0,
      skippedFps: camera.skipped_fps || 0,
      detectionFps: camera.detection_fps || 0,
      detectionEnabled: camera.detection_enabled === true,
      online: (camera.camera_fps || 0) > 0 && (camera.process_fps || 0) > 0,
    }));
    const detectors = Object.entries(stats.detectors || {}).map(([id, detector]) => ({ id, inferenceMs: detector.inference_speed || 0 }));
    const storage = stats.service?.storage?.["/media/frigate/recordings"];
    return NextResponse.json({
      status: "ready",
      version: stats.service?.version || "unknown",
      uptimeSeconds: stats.service?.uptime || 0,
      detectionFps: stats.detection_fps || 0,
      cameras,
      detectors,
      storage: storage ? { totalGiB: (storage.total || 0) / 1024, usedGiB: (storage.used || 0) / 1024, freeGiB: (storage.free || 0) / 1024 } : null,
    });
  } catch {
    return NextResponse.json({ status: "degraded", cameras: [], detectors: [] });
  }
}
