"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Image from "next/image";
import type { Camera } from "@/lib/cameras";
import { zonedDate } from "@/lib/time-zone";

export type EdgeEvent = {
  id: string;
  camera: string;
  label: string;
  startTime: number;
  endTime: number | null;
  score: number | null;
  subLabel: string | null;
  hasClip: boolean;
  hasSnapshot: boolean;
  zones: string[];
  description: string | null;
};

type Props = {
  timeZone: string;
  cameras: Camera[];
  events: EdgeEvent[];
  status: "loading" | "ready" | "degraded" | "disabled" | "error";
  date: string;
  truncated: boolean;
  onDateChange: (date: string) => void;
  onLocate: (event: EdgeEvent) => void;
};

function eventDate(event: EdgeEvent, timeZone: string) {
  return zonedDate(event.startTime * 1000, timeZone);
}

function eventTime(event: EdgeEvent, timeZone: string) {
  return new Intl.DateTimeFormat("en-GB", { timeZone, day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" }).format(new Date(event.startTime * 1000));
}

function duration(event: EdgeEvent) {
  if (!event.endTime) return "In progress";
  return `${Math.max(1, Math.round(event.endTime - event.startTime))} sec`;
}

function EventMedia({ event }: { event: EdgeEvent }) {
  const [fallback, setFallback] = useState(false);
  const [retry, setRetry] = useState(0);
  const [zoom, setZoom] = useState(1);
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const [resolution, setResolution] = useState("");
  const viewport = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; y: number; left: number; top: number } | null>(null);
  const encoded = encodeURIComponent(event.id);
  const changeZoom = (next: number) => {
    const value = Math.max(1, Math.min(4, next));
    setZoom(value);
    if (value === 1) setOffset({ x: 0, y: 0 });
  };
  useEffect(() => {
    if (!fallback || !event.hasClip) return;
    const timer = window.setTimeout(() => { setFallback(false); setRetry((value) => value + 1); }, 15_000);
    return () => window.clearTimeout(timer);
  }, [event.hasClip, fallback]);
  useEffect(() => {
    if (event.hasClip) return;
    // A one-byte request is enough to enqueue this exact recovered event on
    // the host without downloading an incompatible upstream clip.
    void fetch(`/api/events/${encoded}/clip`, { headers: { Range: "bytes=0-0" }, cache: "no-store" }).catch(() => undefined);
  }, [encoded, event.hasClip]);
  const media = event.hasClip && !fallback
    ? <video key={retry} controls playsInline preload="metadata" poster={`/api/events/${encoded}/clean`} src={`/api/events/${encoded}/clip?v=${retry}`} onLoadedMetadata={(mediaEvent) => { const video = mediaEvent.currentTarget; video.defaultPlaybackRate = 1; video.playbackRate = 1; setResolution(`${video.videoWidth}×${video.videoHeight}`); }} onRateChange={(mediaEvent) => { if (mediaEvent.currentTarget.playbackRate !== 1) mediaEvent.currentTarget.playbackRate = 1; }} onError={() => setFallback(true)} />
    : event.hasSnapshot
      ? <span aria-label="High-quality event snapshot" style={{ backgroundImage: `url(/api/events/${encoded}/clean)` }}><i>Preparing browser-compatible HD playback…</i></span>
      : <div>Preparing browser-compatible HD playback…</div>;

  return <>
    <div
      ref={viewport}
      className={`event-media-viewport ${zoom > 1 ? "zoomed" : ""}`}
      onDoubleClick={() => changeZoom(zoom === 1 ? 2 : 1)}
      onPointerDown={(pointer) => {
        if (zoom === 1) return;
        drag.current = { x: pointer.clientX, y: pointer.clientY, left: offset.x, top: offset.y };
        pointer.currentTarget.setPointerCapture(pointer.pointerId);
      }}
      onPointerMove={(pointer) => {
        if (!drag.current) return;
        const limit = 220 * (zoom - 1);
        setOffset({
          x: Math.max(-limit, Math.min(limit, drag.current.left + pointer.clientX - drag.current.x)),
          y: Math.max(-limit, Math.min(limit, drag.current.top + pointer.clientY - drag.current.y)),
        });
      }}
      onPointerUp={() => { drag.current = null; }}
      onPointerCancel={() => { drag.current = null; }}
    >
      <div className="event-media-canvas" style={{ transform: `translate3d(${offset.x}px, ${offset.y}px, 0) scale(${zoom})` }}>{media}</div>
      <span className="event-quality-badge">{fallback ? "Repairing H.264" : resolution || (event.hasClip ? "HD evidence" : "HD playback queued")} · 1×</span>
    </div>
    <div className="event-media-tools" aria-label="Evidence viewing controls">
      <span>Zoom {zoom.toFixed(1)}×{zoom > 1 ? " · drag to inspect" : " · double-click image"}</span>
      <div>
        <button type="button" onClick={() => changeZoom(zoom - .5)} disabled={zoom === 1} aria-label="Zoom out">−</button>
        <button type="button" onClick={() => changeZoom(zoom + .5)} disabled={zoom === 4} aria-label="Zoom in">+</button>
        <button type="button" onClick={() => changeZoom(1)} disabled={zoom === 1}>Fit</button>
        <button type="button" onClick={() => void viewport.current?.requestFullscreen()}>Full screen</button>
      </div>
    </div>
  </>;
}

export function EventBrowser({ timeZone, cameras, events, status, date, truncated, onDateChange, onLocate }: Props) {
  const [camera, setCamera] = useState("all");
  const [label, setLabel] = useState("all");
  const [selectedId, setSelectedId] = useState("");
  const cameraNames = useMemo(() => new Map(cameras.map((item) => [item.id, item.name])), [cameras]);
  const labels = useMemo(() => [...new Set(events.map((event) => event.label))].sort(), [events]);
  const filtered = useMemo(() => events.filter((event) =>
    (camera === "all" || event.camera === camera) &&
    (label === "all" || event.label === label) &&
    (!date || eventDate(event, timeZone) === date)
  ), [camera, date, events, label, timeZone]);
  // Do not make a brand-new HEVC event the default detail merely because it
  // is newest. Keep showing the newest browser-ready event while its immediate
  // successor is converted in the background; an explicit card click can
  // still prioritize any pending event.
  const selected = filtered.find((event) => event.id === selectedId) || filtered.find((event) => event.hasClip) || filtered[0];

  useEffect(() => {
    if (selected && selected.id !== selectedId) setSelectedId(selected.id);
    if (!selected && selectedId) setSelectedId("");
  }, [selected, selectedId]);

  return <section className="app-page events-page" aria-label="AI events">
    <header className="page-heading">
      <div><p className="section-label">Local intelligence</p><h1>AI events</h1><p>Real person and vehicle detections from all eight camera pipelines.</p></div>
      <span className={`pipeline-pill ${status}`}>{status === "ready" ? "Detector online" : status}</span>
    </header>

    <div className="event-filters" aria-label="Event filters">
      <label>Camera<select name="event-camera" value={camera} onChange={(event) => setCamera(event.target.value)}><option value="all">All cameras</option>{cameras.map((item) => <option value={item.id} key={item.id}>{item.name}</option>)}</select></label>
      <label>Object<select name="event-object" value={label} onChange={(event) => setLabel(event.target.value)}><option value="all">All objects</option>{labels.map((item) => <option value={item} key={item}>{item}</option>)}</select></label>
      <label>Date<input name="event-date" type="date" value={date} onChange={(event) => onDateChange(event.target.value)} /></label>
      {(camera !== "all" || label !== "all" || date) && <button type="button" onClick={() => { setCamera("all"); setLabel("all"); onDateChange(""); }}>Clear filters</button>}
      <span>{filtered.length} of {events.length}{truncated ? "+" : ""} events</span>
    </div>

    {status === "loading" ? <div className="page-empty"><strong>Reading event index…</strong><span>Frigate is preparing the latest detections.</span></div> : filtered.length === 0 ? <div className="page-empty"><strong>No matching detections yet</strong><span>All eight camera pipelines are active. New real detections will appear here automatically; the prototype does not fabricate events.</span></div> : <div className="event-workspace">
      <div className="event-grid">
        {filtered.map((event) => <button type="button" className={`event-card ${selected?.id === event.id ? "selected" : ""}`} onClick={() => setSelectedId(event.id)} key={event.id}>
          <span className="event-thumb">{event.hasSnapshot ? <Image unoptimized fill sizes="(max-width: 700px) 50vw, 22vw" src={`/api/events/${encodeURIComponent(event.id)}/clean`} alt={`${event.label} detected by ${cameraNames.get(event.camera) || event.camera}`} /> : <i>Preparing evidence</i>}<b>{event.label}</b><em>{event.hasClip ? "▶ HD" : "Processing"}</em></span>
          <span className="event-card-copy"><strong>{cameraNames.get(event.camera) || event.camera}</strong><small>{eventTime(event, timeZone)} · {duration(event)}</small></span>
          <span className="event-score">{event.score == null ? "—" : `${Math.round(event.score * 100)}%`}</span>
        </button>)}
      </div>

      {selected && <aside className="event-detail">
        <div className="event-media">
          <EventMedia event={selected} key={selected.id} />
        </div>
        <div className="event-detail-copy"><p className="section-label">{selected.label}</p><h2>{cameraNames.get(selected.camera) || selected.camera}</h2><p>{eventTime(selected, timeZone)} · {duration(selected)}</p>{selected.subLabel && <p>Recognized as {selected.subLabel}</p>}{selected.description && <p>{selected.description}</p>}{selected.zones.length > 0 && <p>Zones: {selected.zones.join(", ")}</p>}<div className="event-detail-actions"><button type="button" onClick={() => onLocate(selected)}>Locate on NVR timeline</button>{selected.hasClip && <a href={`/api/events/${encodeURIComponent(selected.id)}/clip`} download>Download HD clip</a>}{selected.hasSnapshot && <a href={`/api/events/${encodeURIComponent(selected.id)}/clean`} target="_blank" rel="noreferrer">Open full still</a>}</div></div>
      </aside>}
    </div>}
  </section>;
}
