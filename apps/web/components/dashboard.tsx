"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { SiteWifi } from "@/lib/site-wifi";
import type { Camera } from "@/lib/cameras";
import { MobileStatus } from "@/components/mobile-status";
import { LivePlayer } from "@/components/live-player";
import { EventBrowser, type EdgeEvent } from "@/components/event-browser";
import { SystemPanel } from "@/components/system-panel";
import { BackfillPanel } from "@/components/backfill-panel";
import { recordingCoverage, interiorGaps } from "@/lib/processing-coverage";
import { visiblePoll } from "@/lib/visible-poll";
import { apiResponse } from "@/lib/client-api";
import { zonedClock, zonedDate, zonedSecondOfDay } from "@/lib/time-zone";

type Recording = { start: string; end: string; kind: "continuous" | "event" | "other"; events: string[] };
type Quality = "high" | "low";
type Granularity = "day" | "sixHours" | "hour";
type LayoutMode = "single" | "grid";
type AppView = "monitor" | "events" | "backfill" | "system";
type EventsState = { source: string; status: "loading" | "ready" | "degraded" | "disabled" | "error"; events: EdgeEvent[]; truncated: boolean };
type TimelinePreview = { key: string; seconds: number; left: number; state: "loading" | "ready" | "unavailable" | "future"; image?: string };

function secondsFromTime(value: string) {
  const match = value.match(/(\d{2}):(\d{2}):(\d{2})$/);
  return match ? Number(match[1]) * 3600 + Number(match[2]) * 60 + Number(match[3]) : 0;
}

function clock(seconds: number, includeSeconds = false) {
  const safe = Math.max(0, Math.min(86399, Math.round(seconds)));
  const hour = Math.floor(safe / 3600);
  const minute = Math.floor((safe % 3600) / 60);
  const second = safe % 60;
  return `${String(hour).padStart(2, "0")}:${String(minute).padStart(2, "0")}${includeSeconds ? `:${String(second).padStart(2, "0")}` : ""}`;
}

function domainFor(granularity: Granularity, playhead: number) {
  if (granularity === "day") return { start: 0, end: 86400, label: "24h" };
  const span = granularity === "sixHours" ? 6 * 3600 : 3600;
  const start = Math.max(0, Math.min(86400 - span, playhead - span / 2));
  return { start, end: start + span, label: granularity === "sixHours" ? "6h" : "1h" };
}

function percentageInDomain(value: number, domain: { start: number; end: number }) {
  return ((value - domain.start) / (domain.end - domain.start)) * 100;
}

function visibleRange(range: { start: number; end: number }, domain: { start: number; end: number }) {
  const start = Math.max(range.start, domain.start);
  const end = Math.min(range.end, domain.end);
  if (end <= start) return null;
  return { left: percentageInDomain(start, domain), width: ((end - start) / (domain.end - domain.start)) * 100 };
}

function eventSecond(event: EdgeEvent, timeZone: string) {
  return zonedSecondOfDay(event.startTime * 1000, timeZone);
}

function eventDate(event: EdgeEvent, timeZone: string) {
  return zonedDate(event.startTime * 1000, timeZone);
}

function eventClock(event: EdgeEvent, timeZone: string) {
  return zonedClock(event.startTime * 1000, timeZone);
}

function currentSeconds(timeZone: string) {
  return zonedSecondOfDay(Date.now(), timeZone);
}

export function Dashboard({ cameras, today, initialSeconds, timeZone, initialWifi }: { initialWifi: SiteWifi; cameras: Camera[]; today: string; initialSeconds: number; timeZone: string }) {
  const [wifi, setWifi] = useState(initialWifi);
  const paused = wifi === "mismatch" || wifi === "unconfirmed";
  useEffect(() => {
    if (initialWifi === "disabled") return;
    let disposed = false;
    let pending = false;
    async function refresh() {
      if (pending || document.hidden) return;
      pending = true;
      try {
        const res = await fetch("/api/health", { cache: "no-store", signal: AbortSignal.timeout(6500) });
        const state = res.ok ? (await res.json()).wifi : null;
        if (!disposed) setWifi(state === "matched" || state === "mismatch" ? state : "unconfirmed");
      } catch {
        if (!disposed) setWifi("unconfirmed");
      } finally { pending = false; }
    }
    const timer = window.setInterval(refresh, 30_000);
    document.addEventListener("visibilitychange", refresh);
    window.addEventListener("online", refresh);
    return () => {
      disposed = true;
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refresh);
      window.removeEventListener("online", refresh);
    };
  }, [initialWifi]);
  const [cameraList, setCameraList] = useState(cameras);
  const [view, setView] = useState<AppView>("monitor");
  const [cameraId, setCameraId] = useState(() => cameras[0].id);
  const [layoutMode, setLayoutMode] = useState<LayoutMode>("single");
  const [gridCameraIds, setGridCameraIds] = useState(() => new Set(cameras.map((camera) => camera.id)));
  const [quality, setQuality] = useState<Quality>("low");
  const [gridPage, setGridPage] = useState(0);
  const [mode, setMode] = useState<"live" | "playback">("live");
  const [date, setDate] = useState(today);
  const [eventsDate, setEventsDate] = useState(today);
  // The server-calculated value keeps the first client render identical to
  // the HTML response; calling currentSeconds here caused a hydration error
  // whenever the clock advanced between server render and hydration.
  const [playhead, setPlayhead] = useState(initialSeconds);
  const [recordings, setRecordings] = useState<Recording[]>([]);
  const [earliest, setEarliest] = useState<string | null>(null);
  const [indexState, setIndexState] = useState<"loading" | "ready" | "error">("loading");
  const [indexRevision, setIndexRevision] = useState(0);
  const [playbackStream, setPlaybackStream] = useState("");
  const [playbackHasAudio, setPlaybackHasAudio] = useState(false);
  const [revision, setRevision] = useState(0);
  const [message, setMessage] = useState("");
  const [starting, setStarting] = useState(false);
  const [granularity, setGranularity] = useState<Granularity>("day");
  const [edgeEvents, setEdgeEvents] = useState<EventsState>({ source: "unknown", status: "loading", events: [], truncated: false });
  const [timelinePreview, setTimelinePreview] = useState<TimelinePreview | null>(null);
  const previewTimer = useRef<number | undefined>(undefined);
  const previewRequest = useRef<AbortController | null>(null);
  const previewCache = useRef(new Map<string, string>());
  const camera = cameraList.find((item) => item.id === cameraId) || cameraList[0];
  const gridCameras = cameraList.filter((item) => gridCameraIds.has(item.id));
  const gridPageCount = Math.max(1, Math.ceil(gridCameras.length / 4));
  const currentGridPage = Math.min(gridPage, gridPageCount - 1);
  const visibleGridCameras = gridCameras.slice(currentGridPage * 4, currentGridPage * 4 + 4);
  const gridAudioCount = gridCameras.filter((item) => item.audio?.live).length;

  useEffect(() => {
    let active = true;
    const refresh = (signal: AbortSignal) => apiResponse("/api/cameras", { cache: "no-store", signal })
      .then((response) => response.ok ? response.json() : Promise.reject(new Error("Camera discovery failed")))
      .then((data: { cameras?: Camera[] }) => {
        if (active && !signal.aborted && Array.isArray(data.cameras) && data.cameras.length > 0) setCameraList(data.cameras);
      })
      .catch(() => undefined);
    const stop = visiblePoll(refresh, 60_000);
    return () => { active = false; stop(); };
  }, []);

  useEffect(() => () => {
    window.clearTimeout(previewTimer.current);
    previewRequest.current?.abort();
    for (const url of previewCache.current.values()) URL.revokeObjectURL(url);
  }, []);

  useEffect(() => {
    if (view !== "monitor" || layoutMode !== "single") return;
    let active = true;
    let first = true;
    const refresh = (signal: AbortSignal) => {
      if (first) {
        first = false;
        setIndexState("loading");
        setMessage("");
      }
      return apiResponse(`/api/recordings?camera=${encodeURIComponent(cameraId)}&date=${date}`, { signal, cache: "no-store" })
        .then(async (response) => {
          if (!response.ok) throw new Error("Recording index request failed");
          return response.json();
        })
        .then((data: { recordings: Recording[]; earliest: string | null }) => {
          if (!active || signal.aborted) return;
          setRecordings(data.recordings);
          setEarliest(data.earliest);
          setIndexState("ready");
        })
        .catch((error) => {
          if (active && !signal.aborted && error.name !== "AbortError") setIndexState("error");
        });
    };
    const stop = visiblePoll(refresh, date === today ? 30_000 : undefined);
    return () => { active = false; stop(); };
  }, [cameraId, date, indexRevision, today, view, layoutMode]);

  useEffect(() => {
    let active = true;
    const refresh = (signal: AbortSignal) => {
      const queryDate = view === "events" ? eventsDate : date;
      const query = queryDate ? `?date=${encodeURIComponent(queryDate)}` : "";
      return apiResponse(`/api/events${query}`, { signal, cache: "no-store" })
        .then(async (response) => {
          if (!response.ok) throw new Error("Event request failed");
          return response.json();
        })
        .then((data: { source?: string; degraded?: boolean; events?: EdgeEvent[]; truncated?: boolean }) => {
          if (!active || signal.aborted) return;
          setEdgeEvents({
            source: data.source || "unknown",
            status: data.source === "disabled" ? "disabled" : data.degraded ? "degraded" : "ready",
            events: Array.isArray(data.events) ? data.events : [],
            truncated: Boolean(data.truncated),
          });
        })
        .catch((error) => {
          if (active && !signal.aborted && error.name !== "AbortError") setEdgeEvents({ source: "unknown", status: "error", events: [], truncated: false });
        });
    };
    const stop = visiblePoll(refresh, 15_000);
    return () => { active = false; stop(); };
  }, [date, eventsDate, view]);

  const coverage = useMemo(() => recordingCoverage(recordings, date), [recordings, date]);
  const gaps = useMemo(() => interiorGaps(coverage), [coverage]);
  const coverageRef = useRef(coverage);
  coverageRef.current = coverage;
  const nvrEvents = useMemo(() => recordings.filter((item) => item.kind === "event"), [recordings]);
  const cameraEvents = useMemo(() => edgeEvents.events.filter((event) => event.camera === cameraId && eventDate(event, timeZone) === date), [cameraId, date, edgeEvents.events, timeZone]);
  const domain = useMemo(() => domainFor(granularity, playhead), [granularity, playhead]);
  const visibleCoverage = useMemo(() => coverage.flatMap((range) => visibleRange(range, domain) || []), [coverage, domain]);
  // Pointer handlers can fire on the DOM node from the render immediately
  // before a date-index response commits. Read the latest coverage through a
  // ref so the first stationary hover cannot falsely say "No archived video".
  const available = useCallback((seconds: number) => coverageRef.current.some((range) => seconds >= range.start && seconds <= range.end), []);

  const previewTimeline = useCallback((event: React.PointerEvent<HTMLInputElement>) => {
    const rect = event.currentTarget.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width));
    const seconds = Math.round(domain.start + ratio * (domain.end - domain.start));
    const bucket = Math.floor(seconds / 10) * 10;
    const left = Math.max(8, Math.min(92, ratio * 100));
    window.clearTimeout(previewTimer.current);

    if (date === today && seconds > currentSeconds(timeZone)) {
      previewRequest.current?.abort();
      setTimelinePreview({ key: `future:${seconds}`, seconds, left, state: "future" });
      return;
    }

    if (!available(seconds)) {
      previewRequest.current?.abort();
      setTimelinePreview({ key: `unavailable:${seconds}`, seconds, left, state: "unavailable" });
      return;
    }

    const key = `${cameraId}:${date}:${bucket}`;
    const cached = previewCache.current.get(key);
    if (cached) {
      setTimelinePreview({ key, seconds, left, state: "ready", image: cached });
      return;
    }

    setTimelinePreview({ key, seconds, left, state: "loading" });
    previewTimer.current = window.setTimeout(async () => {
      previewRequest.current?.abort();
      const controller = new AbortController();
      previewRequest.current = controller;
      try {
        const response = await apiResponse(`/api/preview?camera=${encodeURIComponent(cameraId)}&date=${date}&seconds=${bucket}`, { signal: controller.signal });
        if (!response.ok) throw new Error("Preview request failed");
        const url = URL.createObjectURL(await response.blob());
        previewCache.current.set(key, url);
        while (previewCache.current.size > 48) {
          const oldest = previewCache.current.entries().next().value as [string, string] | undefined;
          if (!oldest) break;
          previewCache.current.delete(oldest[0]);
          URL.revokeObjectURL(oldest[1]);
        }
        setTimelinePreview((current) => current?.key === key ? { ...current, state: "ready", image: url } : current);
      } catch (error) {
        if (!(error instanceof DOMException && error.name === "AbortError")) {
          setTimelinePreview((current) => current?.key === key ? { ...current, state: "unavailable" } : current);
        }
      }
    }, 350);
  }, [available, cameraId, date, domain, timeZone, today]);

  const leaveTimeline = useCallback(() => {
    window.clearTimeout(previewTimer.current);
    previewRequest.current?.abort();
    setTimelinePreview(null);
  }, []);

  const startPlayback = useCallback(async (seconds: number, selectedQuality: Quality = quality) => {
    if (!available(seconds)) {
      setMessage("No NVR recording exists at this time.");
      return;
    }
    setStarting(true);
    setMessage("");
    const start = `${date} ${clock(seconds, true)}`;
    try {
      const response = await apiResponse("/api/playback", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ camera: cameraId, start, quality: selectedQuality }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Playback could not be started");
      setPlaybackStream(data.stream);
      setPlaybackHasAudio(data.audio === true);
      setMode("playback");
      setRevision(Date.now());
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Playback could not be started");
    } finally {
      setStarting(false);
    }
  }, [available, cameraId, date, quality]);

  function changeCamera(id: string) {
    setCameraId(id);
    setLayoutMode("single");
    setMode("live");
    setPlaybackStream("");
    setPlaybackHasAudio(false);
    setRevision(Date.now());
  }

  function showGrid() {
    if (gridCameraIds.size === 0) setGridCameraIds(new Set(cameraList.map((item) => item.id)));
    setLayoutMode("grid");
    setMode("live");
    setQuality("low");
    setPlaybackStream("");
    setPlaybackHasAudio(false);
    setRevision(Date.now());
  }

  function toggleGridCamera(id: string) {
    setGridCameraIds((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function changeQuality(next: Quality) {
    setQuality(next);
    if (mode === "playback") void startPlayback(playhead, next);
    else setRevision(Date.now());
  }

  function locateEvent(event: EdgeEvent) {
    setCameraId(event.camera);
    setDate(eventDate(event, timeZone));
    setPlayhead(eventSecond(event, timeZone));
    setLayoutMode("single");
    setMode("live");
    setPlaybackStream("");
    setPlaybackHasAudio(false);
    setView("monitor");
  }

  const stream = mode === "live" ? `${cameraId}_${quality}` : playbackStream;
  const coveredHours = coverage.reduce((total, range) => total + Math.max(0, range.end - range.start), 0) / 3600;

  return <main className="console-shell">
    <header className="console-header">
      <div className="brand"><span className="brand-mark">CE</span><div><strong>CCTV Edge</strong><small>Local video console</small></div></div>
      <nav className="primary-nav" aria-label="Primary"><button className={view === "monitor" ? "active" : ""} type="button" onClick={() => setView("monitor")}>Monitor</button><button className={view === "events" ? "active" : ""} type="button" onClick={() => setView("events")}>Events <i>{edgeEvents.events.length}{edgeEvents.truncated ? "+" : ""}</i></button><button className={view === "backfill" ? "active" : ""} type="button" onClick={() => setView("backfill")}>Backfill</button><button className={view === "system" ? "active" : ""} type="button" onClick={() => setView("system")}>System</button></nav>
      <div className="header-actions"><span className="edge-state">Private console</span><form action="/api/auth/logout" method="post"><button className="icon-button" type="submit" aria-label="Sign out">↗</button></form></div>
    </header>

    <MobileStatus />
    {paused && <p className="connection-banner" role="status">
      {wifi === "mismatch" ? "The camera server is on a different Wi-Fi network." : "The camera server’s Wi-Fi connection could not be verified."}
      {" "}Video is paused. The console checks again every 30 seconds.
    </p>}

    {view === "monitor" && <section className="workspace">
      <div className="viewer-column">
        <div className="viewer-toolbar">
          <div><p className="section-label">{layoutMode === "grid" ? `Live grid · ${gridCameras.length} selected` : mode === "live" ? "Live monitor" : "NVR playback"}</p><h1>{layoutMode === "grid" ? "Camera wall" : camera.name}</h1></div>
          <div className="toolbar-controls">
            <span className={`audio-status ${layoutMode === "grid" ? gridAudioCount > 0 ? "available" : "unavailable" : mode === "playback" ? playbackHasAudio ? "available" : "unavailable" : camera.audio?.live ? "available" : "unavailable"}`}>
              <i aria-hidden="true" />
              {layoutMode === "grid" ? `${gridAudioCount} audio feed${gridAudioCount === 1 ? "" : "s"}` : mode === "playback" ? playbackHasAudio ? `Playback audio · +${camera.audio?.gainDb || 20} dB` : "No audio in this recording" : camera.audio?.live ? `Live audio · ${camera.audio.codec || "mic"}${camera.audio.gainDb ? ` · +${camera.audio.gainDb} dB` : ""}` : "No camera audio"}
            </span>
            <div className="layout-control" aria-label="Monitor layout">
              <button className={layoutMode === "single" ? "selected" : ""} onClick={() => setLayoutMode("single")} type="button">Single</button>
              <button className={layoutMode === "grid" ? "selected" : ""} onClick={showGrid} type="button">Grid</button>
            </div>
            <div className="quality-control" aria-label="Video quality">
              <button className={quality === "low" ? "selected" : ""} onClick={() => changeQuality("low")} type="button">SD <small>sub</small></button>
              <button className={quality === "high" ? "selected" : ""} onClick={() => changeQuality("high")} type="button">HD <small>main</small></button>
            </div>
            <button className={`live-button ${mode === "live" ? "is-live" : ""}`} onClick={() => { setMode("live"); setPlayhead(currentSeconds(timeZone)); setRevision(Date.now()); }} type="button"><i />{mode === "live" ? "Live" : "Go live"}</button>
          </div>
        </div>

        {layoutMode === "grid" ? <div className={`video-grid count-${visibleGridCameras.length}`}>
          {gridCameras.length > 0 ? visibleGridCameras.map((item) => <article className="grid-camera" key={item.id}>
            <LivePlayer paused={paused} cameraId={item.id} stream={`${item.id}_${quality}`} title={item.name} revision={revision} hasAudio={item.audio?.live} />
            <div className="grid-camera-label"><span>{paused ? "Paused" : quality === "low" ? "SD" : "HD"}</span><strong>{item.name}</strong><small>CH {String(item.channel).padStart(2, "0")}{item.audio?.live ? " · AUDIO" : ""}</small></div>
            <button className="grid-focus" type="button" onClick={() => changeCamera(item.id)} aria-label={`Open ${item.name} in single view`}>↗</button>
          </article>) : <div className="empty-grid"><strong>No cameras selected</strong><span>Choose cameras from the list or select all.</span></div>}
        </div> : <div className="video-stage">
          {stream ? <LivePlayer paused={paused} cameraId={camera.id} stream={stream} title={camera.name} revision={revision} hasAudio={mode === "live" ? camera.audio?.live : playbackHasAudio} /> : <div className="video-loading">Preparing playback…</div>}
          <div className="video-badge">{mode === "live" ? "LIVE" : `${date} · ${clock(playhead, true)}`}</div>
        </div>}

        {layoutMode === "grid" && <div className="grid-paging" aria-label="Camera pages">
          <button type="button" disabled={currentGridPage === 0} onClick={() => setGridPage(currentGridPage - 1)}>Previous</button>
          <span>Page {currentGridPage + 1} of {gridPageCount} · up to 4 live feeds</span>
          <button type="button" disabled={currentGridPage + 1 >= gridPageCount} onClick={() => setGridPage(currentGridPage + 1)}>Next</button>
        </div>}

        {layoutMode === "single" && <section className="timeline-panel" aria-label="Recording timeline">
          <div className="timeline-heading">
            <div className="date-control"><label htmlFor="recording-date">Recording date</label><input id="recording-date" type="date" value={date} min={earliest?.slice(0, 10)} max={today} onChange={(event) => { setDate(event.target.value); setMode("live"); }} /></div>
            <div className="timeline-summary">
              {indexState === "loading" && "Reading NVR index…"}
              {indexState === "ready" && `${coveredHours.toFixed(1)} hours recorded · ${nvrEvents.length} NVR motion segments · ${cameraEvents.length} AI events`}
              {indexState === "error" && <span>NVR timeline unavailable <button className="retry-index" type="button" onClick={() => setIndexRevision((value) => value + 1)}>Retry</button></span>}
            </div>
            <div className="granularity-control" aria-label="Timeline granularity">
              <button className={granularity === "day" ? "selected" : ""} onClick={() => setGranularity("day")} type="button">Day</button>
              <button className={granularity === "sixHours" ? "selected" : ""} onClick={() => setGranularity("sixHours")} type="button">6h</button>
              <button className={granularity === "hour" ? "selected" : ""} onClick={() => setGranularity("hour")} type="button">1h</button>
            </div>
            <strong className="playhead-time">{clock(playhead, true)}</strong>
          </div>
          <div className="timeline-track">
            {timelinePreview && <div className={`timeline-preview ${timelinePreview.state}`} style={{ left: `${timelinePreview.left}%` }}>
              {timelinePreview.image ? <span className="timeline-preview-image" role="img" aria-label={`Preview at ${clock(timelinePreview.seconds, true)}`} style={{ backgroundImage: `url(${timelinePreview.image})` }} /> : <span className="timeline-preview-placeholder">{timelinePreview.state === "loading" ? "Loading frame…" : timelinePreview.state === "future" ? "Future time" : "No archived video"}</span>}
              <strong>{clock(timelinePreview.seconds, true)}</strong>
            </div>}
            <div className="availability" aria-hidden="true">{visibleCoverage.map((range, index) => <i key={`${range.left}-${range.width}-${index}`} style={{ left: `${range.left}%`, width: `${Math.max(.08, range.width)}%` }} />)}</div>
            <div className="event-marks" aria-hidden="true">{nvrEvents.map((event, index) => { const second = secondsFromTime(event.start); return second >= domain.start && second <= domain.end ? <i className="nvr-event" key={`${event.start}-${index}`} style={{ left: `${percentageInDomain(second, domain)}%` }} /> : null; })}{cameraEvents.map((event) => { const second = eventSecond(event, timeZone); return second >= domain.start && second <= domain.end ? <i className="ai-event" key={event.id} style={{ left: `${percentageInDomain(second, domain)}%` }} /> : null; })}</div>
            <span className="playhead-marker" aria-hidden="true" style={{ left: `${percentageInDomain(playhead, domain)}%` }} />
            <input aria-label="Time of day" type="range" min={domain.start} max={domain.end - 1} step="1" value={Math.max(domain.start, Math.min(domain.end - 1, playhead))} onChange={(event) => setPlayhead(Number(event.target.value))} onPointerMove={previewTimeline} onPointerLeave={leaveTimeline} onPointerUp={(event) => void startPlayback(Number(event.currentTarget.value))} onKeyUp={(event) => { if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) void startPlayback(Number(event.currentTarget.value)); }} />
          </div>
          <div className="timeline-ticks" aria-hidden="true">{[0, .25, .5, .75, 1].map((part) => { const second = domain.start + (domain.end - domain.start) * part; return <span key={part}>{clock(second)}</span>; })}</div>
          <div className="timeline-footer"><span><i className="coverage-key" /> Recorded</span><span><i className="event-key" /> NVR motion</span><span><i className="ai-event-key" /> AI event</span><span>{earliest ? `Storage available from ${earliest}` : "Checking retention start"}</span></div>
          {indexState === "ready" && (gaps.length > 0 || recordings.length >= 5000) && <details className="archive-check">
            <summary>{gaps.length} interval{gaps.length === 1 ? "" : "s"} of at least one minute between indexed recordings{recordings.length >= 5000 ? " · index may be incomplete" : ""}</summary>
            <p>Check expected schedules and playback. Motion-only recording can leave normal gaps. Times cover the loaded index between the first and last files.</p>
            {gaps.slice(0, 5).map(gap => <div key={gap.start}>{clock(gap.start, true)} – {clock(gap.end, true)} · {Math.floor((gap.end-gap.start)/60)} min</div>)}
            {gaps.length > 5 && <p>Showing the first five intervals.</p>}
          </details>}
          {(message || starting) && <p className={`timeline-message ${message ? "error-text" : ""}`}>{starting ? "Starting NVR playback…" : message}</p>}
        </section>}
      </div>

      <aside className={`camera-rail ${layoutMode === "grid" ? "grid-selection" : ""}`}>
        <div className="rail-heading"><div><p className="section-label">Cameras</p><h2>{cameraList.length} channels</h2></div>{layoutMode === "grid" ? <div className="rail-actions"><button type="button" onClick={() => setGridCameraIds(new Set(cameraList.map((item) => item.id)))}>All</button><button type="button" onClick={() => setGridCameraIds(new Set())}>Clear</button></div> : <span>Auto</span>}</div>
        <div className="camera-list">{cameraList.map((item) => { const selected = layoutMode === "grid" ? gridCameraIds.has(item.id) : item.id === cameraId; return <button type="button" className={selected ? "camera-row selected" : "camera-row"} onClick={() => layoutMode === "grid" ? toggleGridCamera(item.id) : changeCamera(item.id)} aria-pressed={selected} key={item.id}>
          <span className="camera-number">{layoutMode === "grid" ? <i className="selection-mark">{selected ? "✓" : ""}</i> : String(item.channel).padStart(2, "0")}</span><span className="camera-copy"><strong>{item.name}</strong><small>{item.location}{item.model ? ` · ${item.model}` : ""}</small></span><span className={`camera-state ${item.audio?.live ? "has-audio" : ""}`}>{layoutMode === "grid" ? selected ? "Shown" : "Hidden" : item.audio?.live ? "Audio" : "Video"}</span>
        </button>})}</div>
        <div className="rail-note"><span>AI</span><div><strong>{edgeEvents.status === "ready" ? "AI event lane" : "AI event lane not ready"}</strong><p>{edgeEvents.status === "ready" ? `${edgeEvents.events.length}${edgeEvents.truncated ? "+" : ""} Frigate events loaded for ${date}. They are drawn as blue markers on the timeline.` : edgeEvents.status === "disabled" ? "Frigate is disabled, so no AI labels are being fabricated." : "Frigate is starting or unreachable; the NVR recording timeline still remains real."}</p></div></div>
        {cameraEvents.length > 0 && <ol className="event-list">{cameraEvents.slice(0, 8).map((event) => <li key={event.id}><strong>{event.label}</strong><span>{eventClock(event, timeZone)}{event.score != null ? ` · ${Math.round(event.score * 100)}%` : ""}</span></li>)}</ol>}
      </aside>
    </section>}
    {view === "events" && <EventBrowser timeZone={timeZone} cameras={cameraList} events={edgeEvents.events} status={edgeEvents.status} date={eventsDate} truncated={edgeEvents.truncated} onDateChange={setEventsDate} onLocate={locateEvent} />}
    {view === "backfill" && <BackfillPanel cameras={cameraList} today={today} />}
    {view === "system" && <SystemPanel cameras={cameraList} />}
  </main>;
}
