"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import type { Camera } from "@/lib/cameras";
import { apiResponse } from "@/lib/client-api";

type BackfillJob = {
  id: string;
  status: "pending" | "running" | "completed" | "failed" | "cancelled";
  mode: "custom" | "suggested";
  cameras: string[];
  start: string;
  end: string;
  createdAt: string;
  updatedAt: string;
  progress: number;
  phase?: "waiting" | "preparing" | "cancelling" | "detecting" | "extracting" | "completed" | "failed" | "cancelled";
  events?: number;
  error?: string;
  nextAttemptAt?: string;
  attemptStartedAt?: string;
  evidenceReady?: number;
  evidenceFailed?: number;
  evidenceWarning?: string;
  preparation?: {
    updatedAt: string;
    currentCamera: string | null;
    completedCameras: number;
    totalCameras: number;
    progress: number;
    cameras: Array<{
      camera: string;
      status: "pending" | "discovering" | "downloading" | "assembling" | "ready";
      segmentsDownloaded: number;
      segmentsTotal: number;
      segmentsSkipped?: number;
      bytesDownloaded: number;
      replaySeconds?: number;
      elapsedSeconds?: number;
      stageElapsedSeconds?: number;
      stageProgress?: number;
      etaSeconds?: number;
      resumedCheckpoint?: boolean;
    }>;
    elapsedSeconds?: number;
    etaSeconds?: number;
    analysisSeconds?: number;
    totalEtaSeconds?: number;
    estimatedCompletionAt?: string;
  };
};

type SuggestedGap = { camera: string; start: string; end: string; motionSegments: number };
type CoverageRange = { start: string; end: string; seconds: number };
type CoverageCamera = {
  camera: string;
  available: CoverageRange[];
  live: CoverageRange[];
  backfill: CoverageRange[];
  active: Array<CoverageRange & { status: "queued" | "running"; jobId: string }>;
  gaps: CoverageRange[];
  availableSeconds: number;
  processedSeconds: number;
  error: string | null;
};
type CoverageResponse = {
  date: string;
  thresholdMinutes: number;
  trackingStartedAt: string | null;
  cameras: CoverageCamera[];
  error?: string;
};

function previousNight(today: string) {
  // Calendar arithmetic only; "today" is already the NVR-local date.
  const date = new Date(`${today}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() - 1);
  const previous = date.toISOString().slice(0, 10);
  return { start: `${previous}T18:00`, end: `${today}T06:00`, date: previous };
}

function clockRange(start: string, end: string) {
  return `${start.replace("T", " ")} → ${end.replace("T", " ")}`;
}

function clockOnly(value: string) {
  return value.slice(11, 16);
}

function rangeEndClock(range: CoverageRange) {
  return range.end.slice(0, 10) > range.start.slice(0, 10) ? "24:00" : clockOnly(range.end);
}

function timelineStyle(range: CoverageRange) {
  const seconds = (value: string) => {
    const [hour, minute, second] = value.slice(11, 19).split(":").map(Number);
    return hour * 3600 + minute * 60 + (second || 0);
  };
  const start = seconds(range.start);
  const rawEnd = range.end.slice(0, 10) > range.start.slice(0, 10) ? 86400 : seconds(range.end);
  const end = Math.max(start + 1, rawEnd);
  return { left: `${start / 864}%`, width: `${Math.max(.08, (end - start) / 864)}%` };
}

function compactDuration(value: number) {
  const minutes = Math.round(value / 60);
  if (minutes < 60) return `${minutes}m`;
  const hours = Math.floor(minutes / 60);
  const remainder = minutes % 60;
  return remainder ? `${hours}h ${remainder}m` : `${hours}h`;
}

function gapHeat(seconds: number) {
  if (seconds >= 4 * 3600) return "critical";
  if (seconds >= 2 * 3600) return "long";
  return "standard";
}

function bytes(value: number) {
  if (value < 1024 * 1024) return `${Math.round(value / 1024)} KB`;
  return `${(value / (1024 * 1024)).toFixed(value < 100 * 1024 * 1024 ? 1 : 0)} MB`;
}

function duration(value?: number) {
  if (value === undefined || !Number.isFinite(value) || value < 0) return null;
  const minutes = Math.max(1, Math.round(value / 60));
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  const remainder = minutes % 60;
  return remainder ? `${hours}h ${remainder}m` : `${hours}h`;
}

function stageName(status: NonNullable<BackfillJob["preparation"]>["cameras"][number]["status"]) {
  if (status === "discovering") return "Finding recordings";
  if (status === "downloading") return "Downloading";
  if (status === "assembling") return "Building 2 FPS analysis video";
  if (status === "ready") return "Ready";
  return "Waiting";
}

function cameraProgressLabel(camera: NonNullable<BackfillJob["preparation"]>["cameras"][number]) {
  if (camera.status === "discovering") return "Finding recordings";
  if (camera.status === "downloading") return camera.segmentsTotal > 0
    ? `${camera.segmentsDownloaded}/${camera.segmentsTotal} segments${camera.segmentsSkipped ? ` · ${camera.segmentsSkipped} skipped` : ""} · ${bytes(camera.bytesDownloaded)}${camera.etaSeconds ? ` · ~${duration(camera.etaSeconds)} download` : ""}`
    : "Downloading recordings";
  if (camera.status === "assembling") return camera.stageProgress === undefined
    ? `${camera.segmentsTotal} segments downloaded · measuring encode speed`
    : `${Math.round(camera.stageProgress * 100)}% encoded · ${duration(camera.etaSeconds) ? `about ${duration(camera.etaSeconds)} left` : "finishing"}`;
  if (camera.status === "ready") return `${camera.segmentsTotal - (camera.segmentsSkipped || 0)} segments ready${camera.resumedCheckpoint ? " · checkpoint reused" : ""}${camera.segmentsSkipped ? ` · ${camera.segmentsSkipped} skipped` : ""}`;
  return "Waiting";
}

function cameraScheduleLabel(
  preparation: NonNullable<BackfillJob["preparation"]>,
  camera: NonNullable<BackfillJob["preparation"]>["cameras"][number],
  index: number,
) {
  if (camera.status === "ready" || !preparation.etaSeconds) return null;
  const outstanding = preparation.cameras.filter((item) => item.status !== "ready").length;
  const currentIndex = preparation.cameras.findIndex((item) => item.status !== "ready" && item.status !== "pending");
  if (index === currentIndex) {
    return camera.status === "assembling" && camera.etaSeconds
      ? `Estimated ready in ${duration(camera.etaSeconds)}`
      : `Estimated camera ready in ~${duration(preparation.etaSeconds / Math.max(1, outstanding))}`;
  }
  if (camera.status !== "pending") return null;
  const queuedBefore = preparation.cameras.slice(Math.max(0, currentIndex + 1), index).filter((item) => item.status === "pending").length;
  const average = preparation.etaSeconds / Math.max(1, outstanding);
  const currentEta = currentIndex >= 0 ? preparation.cameras[currentIndex].etaSeconds || average : 0;
  const startsIn = currentEta + average * queuedBefore;
  const finishesIn = startsIn + average;
  return `Est. starts ${duration(startsIn)} · ready ${duration(finishesIn)}`;
}

export function BackfillPanel({ cameras, today }: { cameras: Camera[]; today: string }) {
  const defaults = useMemo(() => previousNight(today), [today]);
  const [selected, setSelected] = useState(() => new Set(cameras.map((camera) => camera.id)));
  const [start, setStart] = useState(defaults.start);
  const [end, setEnd] = useState(defaults.end);
  const [scanDate, setScanDate] = useState(defaults.date);
  const [coverageDate, setCoverageDate] = useState(defaults.date);
  const [gapThreshold, setGapThreshold] = useState(60);
  const [jobs, setJobs] = useState<BackfillJob[]>([]);
  const [gaps, setGaps] = useState<SuggestedGap[]>([]);
  const [coverage, setCoverage] = useState<CoverageResponse | null>(null);
  const [gapsTruncated, setGapsTruncated] = useState(false);
  const [message, setMessage] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [scanning, setScanning] = useState(false);
  const [coverageLoading, setCoverageLoading] = useState(true);
  const [coverageError, setCoverageError] = useState("");
  const [coverageRevision, setCoverageRevision] = useState(0);
  const [acting, setActing] = useState("");
  const cameraNames = useMemo(() => new Map(cameras.map((camera) => [camera.id, camera.name])), [cameras]);
  const recommendedGapCount = coverage?.cameras.reduce((total, camera) => total + camera.gaps.length, 0) || 0;

  const refreshJobs = useCallback(async () => {
    const response = await apiResponse("/api/backfill", { cache: "no-store" });
    if (response.ok) setJobs((await response.json() as { jobs: BackfillJob[] }).jobs || []);
  }, []);

  useEffect(() => {
    void refreshJobs();
    const timer = window.setInterval(() => void refreshJobs(), 5000);
    return () => window.clearInterval(timer);
  }, [refreshJobs]);

  useEffect(() => {
    let active = true;
    setCoverageLoading(true);
    setCoverageError("");
    const query = new URLSearchParams({ date: coverageDate, threshold: String(gapThreshold) });
    apiResponse(`/api/backfill/processing-coverage?${query}`, { cache: "no-store" })
      .then(async (response) => {
        const data = await response.json() as CoverageResponse;
        if (!response.ok) throw new Error(data.error || "Processing coverage is unavailable");
        return data;
      })
      .then((data) => { if (active) setCoverage(data); })
      .catch((error) => { if (active) setCoverageError(error instanceof Error ? error.message : "Processing coverage is unavailable"); })
      .finally(() => { if (active) setCoverageLoading(false); });
    return () => { active = false; };
  }, [coverageDate, gapThreshold, coverageRevision]);

  function toggle(camera: string) {
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(camera)) next.delete(camera); else next.add(camera);
      return next;
    });
  }

  async function queue(mode: "custom" | "suggested", rangeStart = start, rangeEnd = end, cameraIds = [...selected]) {
    setSubmitting(true);
    setMessage("");
    try {
      const response = await apiResponse("/api/backfill", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ mode, cameras: cameraIds, start: rangeStart, end: rangeEnd }),
      });
      const data = await response.json() as { error?: string; duplicate?: boolean };
      if (!response.ok) throw new Error(data.error || "Backfill request failed");
      setMessage(data.duplicate ? "That interval is already pending or running." : "Backfill queued. The isolated replay detector will process it without interrupting live monitoring.");
      await refreshJobs();
      setCoverageRevision((value) => value + 1);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Backfill request failed");
    } finally {
      setSubmitting(false);
    }
  }

  async function scan() {
    setScanning(true);
    setMessage("");
    try {
      const query = new URLSearchParams({ date: scanDate, cameras: [...selected].join(",") });
      const response = await apiResponse(`/api/backfill/suggestions?${query}`, { cache: "no-store" });
      const data = await response.json() as { gaps?: SuggestedGap[]; truncated?: boolean; error?: string };
      if (!response.ok) throw new Error(data.error || "Gap scan failed");
      setGaps(data.gaps || []);
      setGapsTruncated(Boolean(data.truncated));
      setMessage(data.gaps?.length ? `Found ${data.gaps.length}${data.truncated ? "+" : ""} motion interval${data.gaps.length === 1 ? "" : "s"} without a matching AI event.` : "No missing AI event intervals were found for that date.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Gap scan failed");
    } finally {
      setScanning(false);
    }
  }

  async function control(job: BackfillJob, action: "cancel" | "resume" | "rerun") {
    const key = `${job.id}:${action}`;
    setActing(key);
    setMessage("");
    try {
      const response = await apiResponse(`/api/backfill/${job.id}`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ action }),
      });
      const data = await response.json() as { error?: string };
      if (!response.ok) throw new Error(data.error || "Backfill action failed");
      setMessage(action === "cancel" ? "Cancellation requested. The worker will stop safely and keep completed camera preparation for resume." : action === "resume" ? "Backfill resumed from its retained camera preparation." : "A fresh run was added to the queue.");
      await refreshJobs();
      setCoverageRevision((value) => value + 1);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Backfill action failed");
    } finally {
      setActing("");
    }
  }

  return <section className="app-page backfill-page">
    <div className="page-heading">
      <div><p className="section-label">Archive recovery</p><h1>Backfill</h1><p>Run the high-resolution detector over NVR archive video. Choose an exact interval, or let the system find NVR motion that has no matching AI event.</p></div>
      <span className="pipeline-pill ready">Live detector isolated</span>
    </div>

    <div className="backfill-layout">
      <section className="backfill-card backfill-request">
        <div className="backfill-card-heading"><div><p className="section-label">01 · Scope</p><h2>Choose cameras</h2></div><div className="rail-actions"><button type="button" onClick={() => setSelected(new Set(cameras.map((camera) => camera.id)))}>All</button><button type="button" onClick={() => setSelected(new Set())}>Clear</button></div></div>
        <div className="backfill-cameras">{cameras.map((camera) => <button type="button" key={camera.id} className={selected.has(camera.id) ? "selected" : ""} aria-pressed={selected.has(camera.id)} onClick={() => toggle(camera.id)}><i>{selected.has(camera.id) ? "✓" : ""}</i><span><strong>{camera.name}</strong><small>CH {String(camera.channel).padStart(2, "0")}</small></span></button>)}</div>

        <div className="backfill-section"><p className="section-label">02 · Custom interval</p><div className="backfill-range"><label htmlFor="backfill-start">Start<input id="backfill-start" name="backfill-start" type="datetime-local" max={`${today}T23:59`} value={start} onChange={(event) => setStart(event.target.value)} /></label><span>→</span><label htmlFor="backfill-end">End<input id="backfill-end" name="backfill-end" type="datetime-local" max={`${today}T23:59`} value={end} onChange={(event) => setEnd(event.target.value)} /></label></div><button className="backfill-primary" disabled={submitting || selected.size === 0} type="button" onClick={() => void queue("custom")}>{submitting ? "Queueing…" : `Queue ${selected.size || 0} camera${selected.size === 1 ? "" : "s"}`}</button></div>

        <div className="backfill-section suggested-scan"><p className="section-label">03 · Find missing AI events</p><p>Compare NVR motion segments with the AI event index. Only unmatched intervals are proposed; nothing is queued automatically.</p><div><input id="backfill-scan-date" name="backfill-scan-date" aria-label="Date to scan" type="date" max={today} value={scanDate} onChange={(event) => setScanDate(event.target.value)} /><button type="button" disabled={scanning || selected.size === 0} onClick={() => void scan()}>{scanning ? "Scanning NVR…" : "Scan selected cameras"}</button></div></div>
        {message && <p className="backfill-message">{message}</p>}
      </section>

      <section className="backfill-card backfill-queue">
        <div className="backfill-card-heading"><div><p className="section-label">Processing</p><h2>Queue</h2></div><span>{jobs.length} job{jobs.length === 1 ? "" : "s"}</span></div>
        {jobs.length === 0 ? <div className="backfill-empty"><strong>No backfills yet</strong><span>A job remains here after reload and reports detector progress and event count.</span></div> : <ol>{jobs.map((job) => {
          const preparation = job.preparation;
          const measuredPreparationElapsed = preparation && job.attemptStartedAt
            ? Math.max(0, (Date.parse(preparation.updatedAt) - Date.parse(job.attemptStartedAt)) / 1000)
            : 0;
          const inferredPreparationEta = preparation && preparation.progress > 0.5
            ? measuredPreparationElapsed * (100 - preparation.progress) / preparation.progress
            : undefined;
          const effectivePreparation = preparation
            ? { ...preparation, etaSeconds: preparation.etaSeconds ?? inferredPreparationEta }
            : undefined;
          const displayProgress = job.phase === "preparing" || job.phase === "cancelling" ? preparation?.progress ?? 0 : job.progress;
          const currentCamera = preparation?.currentCamera ? cameraNames.get(preparation.currentCamera) || preparation.currentCamera : null;
          const statusLabel = job.phase === "cancelling" ? "cancelling" : job.status;
          const preparationEta = duration(effectivePreparation?.etaSeconds);
          const knownAnalysisSeconds = preparation?.analysisSeconds || Math.max(
            0, ...(preparation?.cameras.map((camera) => camera.replaySeconds || 0) || []),
          );
          const analysisRemaining = job.phase === "detecting" && knownAnalysisSeconds
            ? knownAnalysisSeconds * Math.max(0, 1 - job.progress / 100)
            : knownAnalysisSeconds || undefined;
          const analysisEta = duration(analysisRemaining);
          const totalEtaSeconds = preparation?.totalEtaSeconds ?? (
            effectivePreparation?.etaSeconds && knownAnalysisSeconds
              ? effectivePreparation.etaSeconds + knownAnalysisSeconds
              : effectivePreparation?.etaSeconds
          );
          const totalEta = duration(job.phase === "detecting" ? analysisRemaining : totalEtaSeconds);
          const estimatedFinish = job.phase === "detecting" && analysisRemaining
            ? new Date(Date.now() + analysisRemaining * 1000)
            : preparation?.estimatedCompletionAt ? new Date(preparation.estimatedCompletionAt)
            : preparation && totalEtaSeconds ? new Date(Date.parse(preparation.updatedAt) + totalEtaSeconds * 1000)
            : null;
          const stageLabel = job.phase === "preparing"
            ? currentCamera ? `Preparing ${currentCamera} · ${preparation?.completedCameras ?? 0} of ${preparation?.totalCameras ?? job.cameras.length} ready` : "Inspecting NVR archive"
            : job.phase === "cancelling" ? "Stopping safely and retaining completed work"
            : job.phase === "detecting" ? `Analyzing prepared video · ${Math.round(job.progress)}%`
            : job.phase === "extracting" ? "Saving original-quality event evidence"
            : job.status === "pending" ? "Waiting for the current job"
            : job.status === "cancelled" ? "Stopped · prepared cameras retained"
            : job.status === "failed" ? "Stopped after an error"
            : `Analysis complete${job.evidenceReady !== undefined ? ` · ${job.evidenceReady} HD evidence clip${job.evidenceReady === 1 ? "" : "s"}` : ""}`;
          return <li key={job.id}>
            <div className="job-heading"><span className={`job-status ${statusLabel}`}>{statusLabel}</span><strong>{job.cameras.length === cameras.length ? "All cameras" : job.cameras.map((camera) => cameraNames.get(camera) || camera).join(", ")}</strong><small>{job.mode}</small></div>
            <p>{clockRange(job.start, job.end)}</p>
            <div className="job-progress" role="progressbar" aria-label={`Backfill ${statusLabel}`} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(displayProgress)}><i style={{ transform: `scaleX(${Math.max(0, Math.min(100, displayProgress)) / 100})` }} /></div>
            <div className="job-meta"><span>{stageLabel}</span><span>{job.events ?? 0} AI events</span></div>
            {preparation && (job.status === "running" || job.phase === "cancelling" || job.status === "cancelled" || job.status === "failed") && <>
              {(job.status === "running" || job.phase === "cancelling") && <div className="job-estimates" aria-label="Estimated completion times">
                <div><small>{job.phase === "detecting" ? "Analysis remaining" : "Preparation remaining"}</small><strong>{job.phase === "detecting" ? analysisEta ? `~${analysisEta}` : "Calculating…" : preparationEta ? `~${preparationEta}` : "Calculating…"}</strong></div>
                {job.phase !== "detecting" && <div><small>Analysis after preparation</small><strong>{analysisEta ? `≥ ${analysisEta}` : "Pending media scan"}</strong></div>}
                <div className="total"><small>Total job remaining</small><strong>{totalEta ? `~${totalEta}` : "Calculating…"}</strong>{estimatedFinish && <span>Finish around {estimatedFinish.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}</span>}</div>
              </div>}
              {job.phase === "preparing" && preparation.currentCamera && <p className="job-explainer"><b>{stageName(preparation.cameras.find((camera) => camera.camera === preparation.currentCamera)?.status || "pending")}.</b> Downloading and video encoding happen before AI analysis; a camera only increments the ready count after both finish.</p>}
              <div className="camera-preparation" aria-label="Camera preparation progress">
              {preparation.cameras.map((camera, index) => <div key={camera.camera} className={`camera-step ${camera.status}`}>
                <i aria-hidden="true" />
                <span><strong>{cameraNames.get(camera.camera) || camera.camera}<em>{job.phase === "detecting" ? "Analyzing" : stageName(camera.status)}</em></strong><small>{job.phase === "detecting" ? `${Math.round(job.progress)}% analyzed in parallel${analysisEta ? ` · ~${analysisEta} left` : ""}` : cameraProgressLabel(camera)}</small>{job.phase !== "detecting" && effectivePreparation && cameraScheduleLabel(effectivePreparation, camera, index) && <small className="camera-eta">{cameraScheduleLabel(effectivePreparation, camera, index)}</small>}</span>
              </div>)}
              </div>
            </>}
            {job.error && <p className="job-error">{job.error}</p>}
            {job.evidenceWarning && <p className="job-retry">{job.evidenceWarning}</p>}
            {job.nextAttemptAt && <p className="job-retry">Next attempt {new Date(job.nextAttemptAt).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}</p>}
            <div className="job-footer"><span>Updated {new Date(preparation?.updatedAt || job.updatedAt).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}</span><div>
              {(job.status === "pending" || job.status === "running") && job.phase !== "cancelling" && <button className="danger" disabled={Boolean(acting)} type="button" onClick={() => void control(job, "cancel")}>{acting === `${job.id}:cancel` ? "Stopping…" : "Cancel"}</button>}
              {(job.status === "cancelled" || job.status === "failed") && <button disabled={Boolean(acting)} type="button" onClick={() => void control(job, "resume")}>{acting === `${job.id}:resume` ? "Resuming…" : "Resume"}</button>}
              {job.status === "completed" && <button disabled={Boolean(acting)} type="button" onClick={() => void control(job, "rerun")}>{acting === `${job.id}:rerun` ? "Queueing…" : "Run again"}</button>}
            </div></div>
          </li>;
        })}</ol>}
      </section>
    </div>

    <section className="backfill-card coverage-card">
      <div className="coverage-heading">
        <div><p className="section-label">Processing map</p><h2>AI coverage by camera</h2><p>Each camera is grouped separately and gaps are ordered by time. Nearby unverified ranges are consolidated into the largest practical backfill window.</p></div>
        <div className="coverage-controls">
          <label htmlFor="coverage-date">Date<input id="coverage-date" type="date" max={today} value={coverageDate} onChange={(event) => setCoverageDate(event.target.value)} /></label>
          <label htmlFor="coverage-threshold">Recommend gaps<select id="coverage-threshold" value={gapThreshold} onChange={(event) => setGapThreshold(Number(event.target.value))}><option value={30}>≥ 30 min</option><option value={60}>≥ 1 hour</option><option value={120}>≥ 2 hours</option><option value={240}>≥ 4 hours</option></select></label>
          <button type="button" disabled={coverageLoading} onClick={() => setCoverageRevision((value) => value + 1)}>{coverageLoading ? "Scanning…" : "Refresh"}</button>
        </div>
      </div>
      <div className="coverage-summary">
        <span className={recommendedGapCount ? "attention" : "clear"}>{coverageLoading ? "Reading NVR and detector history…" : `${recommendedGapCount} recommended gap${recommendedGapCount === 1 ? "" : "s"}`}</span>
        <div><span><i className="key-retained" />NVR retained</span><span><i className="key-live" />Live observed</span><span><i className="key-backfill" />Backfill verified</span><span><i className="key-active" />Queued / running</span><span><i className="key-gap" />Gap length: amber → red</span></div>
      </div>
      {coverageError ? <div className="backfill-empty compact"><strong>Coverage scan unavailable</strong><span>{coverageError}</span><button type="button" onClick={() => setCoverageRevision((value) => value + 1)}>Try again</button></div>
      : coverageLoading && !coverage ? <div className="coverage-skeleton" aria-label="Loading processing coverage">{cameras.map((camera) => <i key={camera.id} />)}</div>
      : <div className="coverage-table">
        <div className="coverage-time-axis" aria-hidden="true"><span>00:00</span><span>06:00</span><span>12:00</span><span>18:00</span><span>24:00</span></div>
        {coverage?.cameras.map((row) => {
          const camera = cameras.find((item) => item.id === row.camera);
          const coverageRatio = row.availableSeconds ? Math.min(100, row.processedSeconds * 100 / row.availableSeconds) : 0;
          return <article className="coverage-row" key={row.camera}>
            <div className="coverage-camera"><strong>{camera?.name || row.camera}</strong><span>CH {String(camera?.channel || "—").padStart(2, "0")}</span></div>
            <div className="coverage-lane" aria-label={`${camera?.name || row.camera}: ${Math.round(coverageRatio)} percent of retained video has verified AI processing`}>
              <div className="coverage-grid" aria-hidden="true"><i /><i /><i /></div>
              {row.available.map((range, index) => <i className="coverage-range retained" key={`retained-${index}`} style={timelineStyle(range)} />)}
              {row.live.map((range, index) => <i className="coverage-range live" key={`live-${index}`} style={timelineStyle(range)} title={`Live detector observed ${clockOnly(range.start)}–${rangeEndClock(range)}`} />)}
              {row.backfill.map((range, index) => <i className="coverage-range backfill" key={`backfill-${index}`} style={timelineStyle(range)} title={`Backfill verified ${clockOnly(range.start)}–${rangeEndClock(range)}`} />)}
              {row.active.map((range, index) => <i className={`coverage-range active ${range.status}`} key={`active-${index}`} style={timelineStyle(range)} title={`${range.status} ${clockOnly(range.start)}–${rangeEndClock(range)}`} />)}
              {row.gaps.map((gap, index) => <button className={`coverage-gap ${gapHeat(gap.seconds)}`} key={`gap-${index}`} style={timelineStyle(gap)} disabled={submitting} type="button" title={`Backfill recommended: ${clockOnly(gap.start)}–${rangeEndClock(gap)} (${compactDuration(gap.seconds)})`} aria-label={`Queue ${camera?.name || row.camera} backfill from ${clockOnly(gap.start)} to ${rangeEndClock(gap)}`} onClick={() => void queue("custom", gap.start, gap.end, [row.camera])}><span>{gap.seconds >= 2 * 3600 ? compactDuration(gap.seconds) : ""}</span></button>)}
            </div>
            <div className="coverage-stat">{row.error ? <strong className="error">NVR unavailable</strong> : <><strong>{compactDuration(row.processedSeconds)} verified</strong><span>{row.gaps.length ? `${row.gaps.length} gap${row.gaps.length === 1 ? "" : "s"} · click a colored gap to backfill` : row.availableSeconds ? "No large gaps" : "No retained video"}</span></>}</div>
            {row.gaps.length > 0 && <div className="coverage-gap-list" aria-label={`${camera?.name || row.camera} recommended backfill windows`}>
              {row.gaps.map((gap, index) => <button className={gapHeat(gap.seconds)} key={`gap-list-${index}`} disabled={submitting} type="button" onClick={() => void queue("custom", gap.start, gap.end, [row.camera])}><span>{clockOnly(gap.start)}–{rangeEndClock(gap)}</span><strong>{compactDuration(gap.seconds)}</strong></button>)}
            </div>}
          </article>;
        })}
      </div>}
      <p className="coverage-note">“Live observed” begins when this appliance starts recording detector heartbeats. Older time without a heartbeat is unverified—not proof that detection was off. Completed backfills use the exact NVR source segments that were analyzed.</p>
    </section>

    <section className="backfill-card gap-results">
      <div className="backfill-card-heading"><div><p className="section-label">Suggested recovery</p><h2>Unmatched NVR motion</h2></div><span>{gaps.length}{gapsTruncated ? "+" : ""} interval{gaps.length === 1 ? "" : "s"}</span></div>
      {gaps.length === 0 ? <div className="backfill-empty compact"><span>Run a scan to compare real NVR motion intervals against AI events.</span></div> : <div className="gap-table">{gaps.map((gap, index) => <article key={`${gap.camera}-${gap.start}-${index}`}><div><strong>{cameraNames.get(gap.camera) || gap.camera}</strong><span>{clockRange(gap.start, gap.end)}</span></div><small>{gap.motionSegments} NVR motion segment{gap.motionSegments === 1 ? "" : "s"}</small><button disabled={submitting} type="button" onClick={() => void queue("suggested", gap.start, gap.end, [gap.camera])}>Queue interval</button></article>)}</div>}
    </section>

    <p className="backfill-footnote">Backfill downloads retained NVR files over authenticated HTTP, then replays them locally at archive speed. It uses a separate Frigate database and detector service, so live feeds and existing production events remain unchanged.</p>
  </section>;
}
