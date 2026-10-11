export type Camera = {
  id: string;
  name: string;
  location: string;
  channel: number;
  host?: string;
  model?: string;
  audio?: {
    live: boolean;
    codec?: string;
    source?: "high" | "low";
    gainDb?: number;
  };
};

// Display labels from config/cameras.json (see lib/camera-config.ts). A
// channel without a label gets a generic camera_<channel> id.
export type CameraLabel = { id: string; name: string; channel: number };

export function cameraForChannel(channel: number, labels: CameraLabel[] = [], details: Pick<Camera, "host" | "model"> = {}): Camera {
  const label = labels.find((item) => item.channel === channel);
  return {
    id: label?.id || `camera_${channel}`,
    name: label?.name || `Camera ${channel}`,
    location: `Channel ${channel}`,
    channel,
    ...details,
  };
}

// Used when the NVR cannot be reached (and in local development without one):
// the configured cameras, or four generic placeholders when none are set.
export function fallbackCameras(labels: CameraLabel[] = []): Camera[] {
  const channels = labels.length > 0 ? labels.map((label) => label.channel) : [1, 2, 3, 4];
  return [...channels].sort((left, right) => left - right).map((channel) => cameraForChannel(channel, labels));
}
