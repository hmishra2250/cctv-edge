import type { Camera } from "@/lib/cameras";

type AudioCapability = NonNullable<Camera["audio"]>;
type StreamProducer = { medias?: string[]; receivers?: Array<{ codec?: { codec_name?: string; codec_type?: string } }> };
type StreamInfo = { producers?: StreamProducer[] | null };

export const browserAudioGainDb = 20;
const browserAudioGainTemplate = "audio_gain_20db";
const audioProbeConcurrency = 4;

let provisionedSignature = "";
let provisioning: Promise<Camera[]> | undefined;
const audioCapabilities = new Map<string, AudioCapability>();
let capabilitiesExpireAt = 0;

export async function registerStream(gateway: string, name: string, sources: string[]) {
  const query = new URLSearchParams({ name });
  for (const source of sources) query.append("src", source);
  // PUT replaces the named runtime stream. Repeated src parameters are
  // go2rtc's supported multi-source API and let us mix video and audio from
  // different profiles. The generated go2rtc YAML is credential-bearing and
  // deliberately ignored by Git because go2rtc may persist API updates there.
  let response = await fetch(`${gateway}/api/streams?${query}`, { method: "PUT", cache: "no-store" });
  if (!response.ok) response = await fetch(`${gateway}/api/streams?${query}`, { method: "PATCH", cache: "no-store" });
  if (!response.ok) throw new Error(`go2rtc rejected ${name} (${response.status})`);
}

export async function removeStream(gateway: string, name: string) {
  await fetch(`${gateway}/api/streams?src=${encodeURIComponent(name)}`, {
    method: "DELETE",
    cache: "no-store",
  }).catch(() => undefined);
}

function profileMedia(info: StreamInfo) {
  let inspected = false;
  for (const producer of info.producers || []) {
    if ((producer.medias || []).length > 0) inspected = true;
    for (const media of producer.medias || []) {
      const match = media.match(/^audio\s*,[^,]*,\s*([^/,]+)/i);
      if (match) return { inspected: true, codec: match[1].toUpperCase() };
    }
    for (const receiver of producer.receivers || []) {
      if (receiver.codec?.codec_type === "audio" && receiver.codec.codec_name) return { inspected: true, codec: receiver.codec.codec_name.toUpperCase() };
    }
  }
  return { inspected };
}

async function readProfile(gateway: string, stream: string) {
  try {
    const response = await fetch(`${gateway}/api/streams?src=${encodeURIComponent(stream)}`, { cache: "no-store", signal: AbortSignal.timeout(2500) });
    return response.ok ? profileMedia(await response.json() as StreamInfo) : { inspected: false };
  } catch {
    return { inspected: false };
  }
}

export async function inspectStreamAudio(gateway: string, stream: string) {
  let media = await readProfile(gateway, stream);
  if (!media.inspected) {
    // Inactive RTSP aliases contain no SDP in go2rtc's status response. Open a
    // short-lived MP4 consumer, read the negotiated tracks, then close it.
    // This is automatic capability discovery, not an installation-specific
    // camera list or manual ffprobe step.
    const controller = new AbortController();
    let opened: Response | undefined;
    const opening = fetch(`${gateway}/api/stream.mp4?src=${encodeURIComponent(stream)}`, {
      cache: "no-store",
      signal: controller.signal,
    }).then((response) => { opened = response; }).catch(() => undefined);
    try {
      await Promise.race([opening, new Promise((resolve) => setTimeout(resolve, 900))]);
      await new Promise((resolve) => setTimeout(resolve, 250));
      media = await readProfile(gateway, stream);
    } finally {
      controller.abort();
      await opened?.body?.cancel().catch(() => undefined);
    }
  }
  return media;
}

export function browserAudioSource(stream: string) {
  return `ffmpeg:${stream}#audio=opus#raw=${browserAudioGainTemplate}`;
}

async function inspectProfile(gateway: string, cameraId: string, profile: "high" | "low") {
  const media = await inspectStreamAudio(gateway, `${cameraId}_${profile}_src`);
  return media.codec ? { live: true, codec: media.codec, source: profile, gainDb: browserAudioGainDb } satisfies AudioCapability : undefined;
}

async function inspectAudio(gateway: string, cameraId: string) {
  // Cameras commonly expose microphones only on their substream, so inspect
  // low first and fall back to the main stream without assuming either.
  return await inspectProfile(gateway, cameraId, "low") || await inspectProfile(gateway, cameraId, "high") || { live: false };
}

async function inspectCameras(gateway: string, cameras: Camera[]) {
  // A large site must not open every idle camera at once. A camera worker
  // checks low and high sequentially and releases each consumer before moving on.
  let next = 0;
  await Promise.all(Array.from({ length: Math.min(audioProbeConcurrency, cameras.length) }, async () => {
    while (next < cameras.length) {
      const camera = cameras[next++];
      audioCapabilities.set(camera.id, await inspectAudio(gateway, camera.id));
    }
  }));
}

function withCapabilities(cameras: Camera[], audioEnabled: boolean) {
  return cameras.map((camera) => ({ ...camera, audio: (audioEnabled && audioCapabilities.get(camera.id)) || { live: false } }));
}

export async function provisionLiveStreams(cameras: Camera[]) {
  const gateway = process.env.GO2RTC_INTERNAL_URL?.replace(/\/$/, "");
  const username = process.env.CCTV_USERNAME;
  const password = process.env.CCTV_PASSWORD;
  const copyLow = new Set((process.env.LIVE_H264_LOW_COPY || "").split(",").map(id => id.trim()));
  const audioEnabled = process.env.LIVE_AUDIO_DISCOVERY !== "false";
  // Explicit sources are already registered by prepare-config. Preserve their
  // raw aliases while still probing audio and preparing browser renditions.
  const usable = cameras.filter(camera => camera.host ? username && password : process.env.CAMERAS_FILE);
  if (!gateway || process.env.GATEWAY_READ_ONLY === "true" || usable.length === 0) return withCapabilities(cameras, audioEnabled);

  const signature = JSON.stringify([gateway, audioEnabled, [...copyLow], usable.map((camera) => [camera.id, camera.host])]);
  if (signature === provisionedSignature && Date.now() < capabilitiesExpireAt) return withCapabilities(cameras, audioEnabled);
  if (provisioning) return provisioning;

  const auth = `${encodeURIComponent(username || "")}:${encodeURIComponent(password || "")}`;
  provisioning = (async () => {
    if (signature !== provisionedSignature) {
      for (const camera of usable) {
        if (!camera.host) continue;
        const base = `rtsp://${auth}@${camera.host}:554/cam/realmonitor?channel=1`;
        await registerStream(gateway, `${camera.id}_low_src`, [`${base}&subtype=1`]);
        await registerStream(gateway, `${camera.id}_high_src`, [`${base}&subtype=0`]);
      }
    }

    if (audioEnabled) await inspectCameras(gateway, usable);
    else audioCapabilities.clear();

    for (const camera of usable) {
      const capability = audioCapabilities.get(camera.id);
      const audioSource = capability?.live ? browserAudioSource(`${camera.id}_${capability.source}_src`) : undefined;
      await registerStream(gateway, `${camera.id}_low`, [
        copyLow.has(camera.id)
          ? `rtsp://127.0.0.1:8554/${camera.id}_low_src?video=h264#media=video`
          : `ffmpeg:${camera.id}_low_src#video=h264`,
        ...(audioSource ? [audioSource] : []),
      ]);
      await registerStream(gateway, `${camera.id}_high`, [
        `ffmpeg:${camera.id}_high_src#video=h264#width=1280`,
        ...(audioSource ? [audioSource] : []),
      ]);
    }

    provisionedSignature = signature;
    capabilitiesExpireAt = Date.now() + 10 * 60_000;
    return withCapabilities(cameras, audioEnabled);
  })();

  try {
    return await provisioning;
  } finally {
    provisioning = undefined;
  }
}
