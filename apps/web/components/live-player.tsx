import { liveStreamPath } from "@/lib/live-stream-url";

export function LivePlayer({ cameraId, stream, title, revision = 0, hasAudio = false }: { cameraId: string; stream: string; title: string; revision?: number; hasAudio?: boolean }) {
  const source = liveStreamPath(cameraId, stream, revision);

  return (
    <video
      key={`${stream}-${revision}`}
      className="player viewer-frame"
      src={source}
      aria-label={`${title} ${hasAudio ? "video and audio" : "video"}`}
      autoPlay
      controls
      muted
      playsInline
      preload="auto"
    />
  );
}
