import { configuredCameraLabels } from "@/lib/camera-config";
import { cameraForChannel, fallbackCameras, mergeCameras, type Camera } from "@/lib/cameras";
import { nvrGet, withNvrFinder } from "@/lib/nvr";

type RemoteDevice = {
  Address?: string;
  DeviceType?: string;
  Enable?: string;
};

let cached: { expires: number; value: Promise<Camera[]> } | undefined;

function parseRemoteDevices(body: string) {
  const devices = new Map<number, RemoteDevice>();
  for (const line of body.split(/\r?\n/)) {
    const match = line.match(/^table\.RemoteDevice\.uuid:System_CONFIG_NETCAMERA_INFO_(\d+)\.([^=]+)=(.*)$/);
    if (!match) continue;
    const index = Number(match[1]);
    const device = devices.get(index) || {};
    if (["Address", "DeviceType", "Enable"].includes(match[2])) device[match[2] as keyof RemoteDevice] = match[3];
    devices.set(index, device);
  }

  return [...devices.entries()]
    .filter(([, device]) => device.Enable === "true" && /^\d{1,3}(?:\.\d{1,3}){3}$/.test(device.Address || ""))
    .map(([index, device]) => cameraForChannel(index + 1, configuredCameraLabels(), { host: device.Address, model: device.DeviceType }))
    .sort((left, right) => left.channel - right.channel);
}

export async function discoverCameras(refresh = false) {
  if (!process.env.NVR_HOST) return fallbackCameras(configuredCameraLabels());
  if (!refresh && cached && cached.expires > Date.now()) return cached.value;

  const value = withNvrFinder(async () => {
    const body = await nvrGet("/cgi-bin/configManager.cgi?action=getConfig&name=RemoteDevice");
    const cameras = parseRemoteDevices(body);
    if (cameras.length === 0) throw new Error("The NVR reported no enabled remote cameras");
    return mergeCameras(cameras, configuredCameraLabels());
  }).catch((error) => {
    console.error("Camera discovery failed", error instanceof Error ? error.message : error);
    return fallbackCameras(configuredCameraLabels());
  });

  cached = { expires: Date.now() + 60_000, value };
  return value;
}

export async function discoveredCamera(id: string) {
  return (await discoverCameras()).find((camera) => camera.id === id);
}
