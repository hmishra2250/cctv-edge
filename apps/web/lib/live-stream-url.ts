export function liveStreamPath(cameraId: string, stream: string, revision = 0) {
  const params = new URLSearchParams({
    src: stream,
    mp4: "all",
    rev: String(revision),
  });

  return `/api/streams/${encodeURIComponent(cameraId)}/api/stream.mp4?${params}`;
}
