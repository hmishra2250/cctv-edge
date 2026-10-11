import { readFileSync } from "node:fs";
import type { CameraLabel } from "@/lib/cameras";

let cached: CameraLabel[] | undefined;

function isLabel(value: unknown): value is CameraLabel {
  if (!value || typeof value !== "object") return false;
  const item = value as Record<string, unknown>;
  return typeof item.id === "string" && /^[a-z0-9][a-z0-9_]*$/.test(item.id)
    && typeof item.name === "string"
    && typeof item.channel === "number" && Number.isInteger(item.channel) && item.channel > 0;
}

// Reads the id/name/channel list that scripts/prepare-config.sh generates from
// config/cameras.json. CAMERAS_FILE points at it (Docker Compose mounts it at
// /config/cameras.json). Without the file, cameras get generic names.
export function configuredCameraLabels(): CameraLabel[] {
  if (cached) return cached;
  const file = process.env.CAMERAS_FILE;
  if (!file) return (cached = []);
  try {
    const data = JSON.parse(readFileSync(file, "utf8")) as { cameras?: unknown };
    cached = Array.isArray(data.cameras) ? data.cameras.filter(isLabel) : [];
  } catch (error) {
    console.error("Camera labels could not be read", error instanceof Error ? error.message : error);
    cached = [];
  }
  return cached;
}
