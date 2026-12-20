"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Image from "next/image";
import { DEFAULT_REVIEW, matchesReview, reviewRow, validReviewHours, type ReviewFilter } from "@/lib/review-filter";
import type { Camera } from "@/lib/cameras";
import { zonedDate } from "@/lib/time-zone";
import { apiResponse } from "@/lib/client-api";
import { aggregateSummaryCounts, deterministicSummary, SUMMARY_CATEGORIES, type EventSummary } from "@/lib/event-summary";

export type EdgeEvent = {
  id: string;
  camera: string;
  label: string;
  startTime: number;
  endTime: number | null;
  score: number | null;
  falsePositive?: boolean;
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
        <button type="button" onClick={() => viewport.current?.requestFullscreen?.().catch(() => undefined)}>Full screen</button>
      </div>
    </div>
  </>;
}

function DetectionSummary({ events, truncated }: { events: EdgeEvent[]; truncated: boolean }) {
  const counts = useMemo(() => aggregateSummaryCounts(events), [events]);
  const key = JSON.stringify(counts);
  const [answer, setAnswer] = useState<{ key: string; result: EventSummary } | null>(null);
  const [loading, setLoading] = useState(false);
  const results = useRef(new Map<string, EventSummary>());
  const pending = useRef<AbortController | null>(null);
  useEffect(() => () => pending.current?.abort(), []);
  const result = answer?.key === key ? answer.result : null;

  async function summarize() {
    if (loading) return;
    const previous = results.current.get(key);
    if (previous) { setAnswer({ key, result: previous }); return; }
    setLoading(true);
    const controller = new AbortController();
    pending.current = controller;
    let next: EventSummary = { counts, text: deterministicSummary(counts), source: "deterministic", estimated: false, reason: "unavailable" };
    try {
      const response = await apiResponse("/api/event-summary", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ counts }), cache: "no-store", signal: controller.signal,
      });
      if (!response.ok) throw new Error("Summary unavailable");
      next = await response.json() as EventSummary;
    } catch { /* Keep the count-based summary when the optional model cannot respond. */ }
    finally { if (!controller.signal.aborted) setLoading(false); }
    if (controller.signal.aborted) return;
    if (results.current.size >= 32) results.current.delete(results.current.keys().next().value!);
    results.current.set(key, next);
    setAnswer({ key, result: next });
  }

  return <section className="backfill-section" aria-label="Detection summary" style={{ border: "1px solid var(--line)", borderRadius: 8, marginBottom: 20 }}>
    <p className="section-label">Detection totals · पहचान की गिनती</p>
    <dl style={{ display: "flex", flexWrap: "wrap", gap: 16, margin: "12px 0", fontSize: 13 }}>
      {SUMMARY_CATEGORIES.map((category) => <div key={category}><dt style={{ color: "var(--muted)" }}>{category}</dt><dd style={{ margin: "4px 0", fontWeight: 700 }}>{counts[category]}</dd></div>)}
    </dl>
    <p className="muted" style={{ fontSize: 12 }}>Exact counts of the currently loaded, filtered detection records. Repeated detections can include the same person or vehicle.{truncated ? " The event list is truncated, so these counts cover only loaded records." : ""}</p>
    <button className="backfill-primary" type="button" style={{ width: "auto", padding: "0 16px", minHeight: 44 }} disabled={loading || result !== null || events.length > 100_000} onClick={() => void summarize()}>{loading ? "Summarizing…" : result ? "Summary ready" : "Summarize · English + हिन्दी"}</button>
    <p role="status" aria-live="polite" style={{ whiteSpace: "pre-line", fontSize: 13, lineHeight: 1.6 }}>{result?.text || deterministicSummary(counts)}</p>
    <small className="muted">{result?.source === "local-model" ? "Local highlights checked against the exact counts. " : "Count-based summary · गिनती पर आधारित सारांश। "}Only category totals are shared with the optional local model.</small>
  </section>;
}

export function EventBrowser({ timeZone, cameras, events, status, date, truncated, onDateChange, onLocate }: Props) {
  const [camera, setCamera] = useState("all");
  const [label, setLabel] = useState("all");
  const [selectedId, setSelectedId] = useState("");
  const [visibleCount, setVisibleCount] = useState(60);
  const [review, setReview] = useState<ReviewFilter>({ ...DEFAULT_REVIEW });
  const zones = useMemo(() => [...new Set(events.flatMap((event) => event.zones ?? []))].sort(), [events]);
  const reviewActive = review.zone !== "" || review.afterHours || review.personSeconds > 0 || review.evidence !== "all";
  const cameraNames = useMemo(() => new Map(cameras.map((item) => [item.id, item.name])), [cameras]);
  const labels = useMemo(() => [...new Set(events.map((event) => event.label))].sort(), [events]);
  const filtered = useMemo(() => events.filter((event) =>
    (camera === "all" || event.camera === camera) &&
    (label === "all" || event.label === label) &&
    (!date || eventDate(event, timeZone) === date) && matchesReview(event, review, timeZone)
  ), [camera, date, events, label, review, timeZone]);
  useEffect(() => setVisibleCount(60), [camera, date, label, review]);

  function downloadReview() {
    const blob = new Blob([JSON.stringify(filtered.map(reviewRow))], { type: "application/json" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = `review-${date || "loaded"}${truncated || status === "degraded" ? "-partial" : ""}.json`;
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(link.href), 30_000);
  }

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
      <div><p className="section-label">Local intelligence</p><h1>AI events</h1><p>Person and vehicle detections from your configured cameras.</p></div>
      <span className={`pipeline-pill ${status}`}>{status === "ready" ? "Detector online" : status}</span>
    </header>

    <div className="event-filters" aria-label="Event filters">
      <label>Camera<select name="event-camera" value={camera} onChange={(event) => setCamera(event.target.value)}><option value="all">All cameras</option>{cameras.map((item) => <option value={item.id} key={item.id}>{item.name}</option>)}</select></label>
      <label>Object<select name="event-object" value={label} onChange={(event) => setLabel(event.target.value)}><option value="all">All objects</option>{labels.map((item) => <option value={item} key={item}>{item}</option>)}</select></label>
      <label>Date<input name="event-date" type="date" value={date} onChange={(event) => onDateChange(event.target.value)} /></label>
      {(camera !== "all" || label !== "all" || date || reviewActive) && <button type="button" onClick={() => { setCamera("all"); setLabel("all"); setReview({ ...DEFAULT_REVIEW }); onDateChange(""); }}>Clear filters</button>}
      <span>{filtered.length} of {events.length}{truncated ? "+" : ""} events</span>
    </div>

    <details className="event-review" open={reviewActive || undefined}>
      <summary>Review activity{reviewActive ? " · filters active" : ""}</summary>
      <div className="event-filters" aria-label="Activity review filters">
        <label>Zone<select name="review-zone" value={review.zone} onChange={(event) => setReview({ ...review, zone: event.target.value })}><option value="">All zones</option>{zones.map((zone) => <option key={zone} value={zone}>{zone}</option>)}</select></label>
        <label>Observation<select name="review-duration" value={review.personSeconds} onChange={(event) => setReview({ ...review, personSeconds: Number(event.target.value) })}><option value={0}>Any duration / object</option><option value={60}>Person · at least 1 min</option><option value={120}>Person · at least 2 min</option><option value={300}>Person · at least 5 min</option></select></label>
        <label>Evidence<select name="review-evidence" value={review.evidence} onChange={(event) => setReview({ ...review, evidence: event.target.value as ReviewFilter["evidence"] })}><option value="all">All records</option><option value="clip">Playable clip</option><option value="snapshot">Snapshot</option><option value="either">Clip or snapshot</option><option value="pending">Evidence pending</option></select></label>
        <label>Start time<select name="review-hours" value={review.afterHours ? "window" : "any"} onChange={(event) => setReview({ ...review, afterHours: event.target.value === "window" })}><option value="any">Any time</option><option value="window">Within chosen hours</option></select></label>
        {review.afterHours && <><label>From<input name="review-from" type="time" value={review.startsAt} onChange={(event) => setReview({ ...review, startsAt: event.target.value })} /></label><label>Until<input name="review-until" type="time" value={review.endsAt} onChange={(event) => setReview({ ...review, endsAt: event.target.value })} /></label></>}
      </div>
      {review.afterHours && !validReviewHours(review) && <p role="alert">Choose two different valid times to show matching events.</p>}
      <p className="muted">Review the loaded detection records in {timeZone}. Hours match the observed start, including overnight windows. Longer person observations use completed tracks. Review the evidence to decide whether action is needed.{truncated ? " More records may exist outside this loaded list." : ""}</p>
      <button type="button" disabled={!filtered.length || status === "loading"} onClick={downloadReview}>Export filtered events (JSON)</button>
      {reviewActive && <button type="button" onClick={() => setReview({ ...DEFAULT_REVIEW })}>Reset activity filters</button>}
    </details>

    {(status === "ready" || status === "degraded") && <DetectionSummary events={filtered} truncated={truncated} />}

    {status === "loading" ? <div className="page-empty"><strong>Reading event index…</strong><span>Frigate is preparing the latest detections.</span></div> : (status === "error" || status === "disabled") ? <div className="page-empty"><strong>{status === "disabled" ? "Detection is disabled" : "Event service unavailable"}</strong><span>Check System for detector status. Camera live view is available from Monitor.</span></div> : filtered.length === 0 ? <div className="page-empty"><strong>No matching detections yet</strong><span>New detections appear automatically. Check System if you expect activity but no events arrive.</span></div> : <div className="event-workspace">
      <div className="event-grid">
        {filtered.slice(0, visibleCount).map((event) => <button type="button" className={`event-card ${selected?.id === event.id ? "selected" : ""}`} onClick={() => { setSelectedId(event.id); if (window.matchMedia("(max-width: 1020px)").matches) window.setTimeout(() => document.getElementById("event-detail")?.scrollIntoView({ behavior: "smooth", block: "start" }), 0); }} key={event.id}>
          <span className="event-thumb">{event.hasSnapshot ? <Image unoptimized fill sizes="(max-width: 700px) 50vw, 22vw" src={`/api/events/${encodeURIComponent(event.id)}/clean`} alt={`${event.label} detected by ${cameraNames.get(event.camera) || event.camera}`} /> : <i>Preparing evidence</i>}<b>{event.label}</b><em>{event.hasClip ? "▶ HD" : "Processing"}</em></span>
          <span className="event-card-copy"><strong>{cameraNames.get(event.camera) || event.camera}</strong><small>{eventTime(event, timeZone)} · {duration(event)}</small></span>
          <span className="event-score">{event.score == null ? "—" : `${Math.round(event.score * 100)}%`}</span>
        </button>)}
        {visibleCount < filtered.length && <button type="button" className="backfill-primary" style={{ gridColumn: "1 / -1" }} onClick={() => setVisibleCount(count => count + 60)}>Show more events ({visibleCount} of {filtered.length})</button>}
      </div>

      {selected && <aside className="event-detail" id="event-detail" aria-label="Selected event evidence">
        <div className="event-media">
          <EventMedia event={selected} key={selected.id} />
        </div>
        <div className="event-detail-copy"><p className="section-label">{selected.label}</p><h2>{cameraNames.get(selected.camera) || selected.camera}</h2><p>{eventTime(selected, timeZone)} · {duration(selected)}</p>{selected.subLabel && <p>Recognized as {selected.subLabel}</p>}{selected.description && <p>{selected.description}</p>}{selected.zones?.length > 0 && <p>Zones: {selected.zones.join(", ")}</p>}<div className="event-detail-actions"><button type="button" onClick={() => onLocate(selected)}>Locate on NVR timeline</button>{selected.hasClip && <a href={`/api/events/${encodeURIComponent(selected.id)}/clip`} download>Download HD clip</a>}{selected.hasSnapshot && <a href={`/api/events/${encodeURIComponent(selected.id)}/clean`} target="_blank" rel="noreferrer">Open full still</a>}</div></div>
      </aside>}
    </div>}
  </section>;
}
