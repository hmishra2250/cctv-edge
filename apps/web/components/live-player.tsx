"use client";

import { useEffect, useRef, useState } from "react";
import { liveStreamPath } from "@/lib/live-stream-url";
import { releaseVideo } from "@/lib/release-video";

export function LivePlayer({ cameraId, stream, title, revision = 0, hasAudio = false, paused = false }: { paused?: boolean; cameraId: string; stream: string; title: string; revision?: number; hasAudio?: boolean }) {
  const container = useRef<HTMLDivElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const [visible, setVisible] = useState(false);
  const [foreground, setForeground] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [status, setStatus] = useState<"loading" | "playing" | "error">("loading");
  const source = liveStreamPath(cameraId, stream, revision + attempt);
  const active = visible && foreground && !paused;

  useEffect(() => {
    const update = () => setForeground(document.visibilityState === "visible");
    update();
    document.addEventListener("visibilitychange", update);
    const observer = new IntersectionObserver(([entry]) => setVisible(entry.isIntersecting), { rootMargin: "80px" });
    if (container.current) observer.observe(container.current);
    return () => { observer.disconnect(); document.removeEventListener("visibilitychange", update); };
  }, []);

  useEffect(() => {
    setStatus("loading");
    if (!active) return;
    const timer = window.setTimeout(() => setStatus((current) => current === "playing" ? current : "error"), 20_000);
    return () => window.clearTimeout(timer);
  }, [source, active]);

  useEffect(() => {
    const element = video.current;
    if (element) {
      element.src = source;
      return () => releaseVideo(element);
    }
  }, [source, active]);

  return <div ref={container} className="live-player-shell">
    {active && <video
      ref={video}
      key={source}
      className="player viewer-frame"
      aria-label={`${title} ${hasAudio ? "video and audio" : "video"}`}
      autoPlay controls muted playsInline preload="none"
      onPlaying={() => setStatus("playing")}
      onWaiting={() => setStatus("loading")}
      onStalled={() => setStatus("error")}
      onError={() => setStatus("error")}
    />}
    {(!active || status !== "playing") && <div className={`stream-status ${status}`} role="status" aria-live="polite">
      <span>{paused ? "Waiting for camera network" : !active ? "Video paused while out of view" : status === "error" ? "Video unavailable" : "Connecting to camera…"}</span>
      {active && status === "error" && <><small>Check the camera connection or try SD.</small><button type="button" onClick={() => setAttempt((value) => value + 1)}>Reconnect video</button></>}
    </div>}
  </div>;
}
