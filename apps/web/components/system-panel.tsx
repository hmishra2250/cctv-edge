"use client";

import { useEffect, useMemo, useState } from "react";
import type { Camera } from "@/lib/cameras";
import { apiResponse } from "@/lib/client-api";

type SystemState = {
  status: "loading" | "ready" | "degraded" | "disabled";
  version?: string;
  uptimeSeconds?: number;
  detectionFps?: number;
  cameras: Array<{ id: string; cameraFps: number; processFps: number; skippedFps: number; detectionFps: number; detectionEnabled: boolean; online: boolean }>;
  detectors: Array<{ id: string; inferenceMs: number }>;
  storage?: { totalGiB: number; usedGiB: number; freeGiB: number } | null;
};

export function SystemPanel({ cameras }: { cameras: Camera[] }) {
  const [system, setSystem] = useState<SystemState>({ status: "loading", cameras: [], detectors: [] });
  const names = useMemo(() => new Map(cameras.map((camera) => [camera.id, camera.name])), [cameras]);

  useEffect(() => {
    let active = true;
    const refresh = () => apiResponse("/api/system", { cache: "no-store" })
      .then((response) => response.ok ? response.json() : Promise.reject(new Error("System status request failed")))
      .then((data: Partial<SystemState>) => {
        if (!active) return;
        setSystem({
          ...data,
          status: data.status || "degraded",
          cameras: Array.isArray(data.cameras) ? data.cameras : [],
          detectors: Array.isArray(data.detectors) ? data.detectors : [],
        });
      })
      .catch(() => { if (active) setSystem({ status: "degraded", cameras: [], detectors: [] }); });
    void refresh();
    const timer = window.setInterval(refresh, 10_000);
    return () => { active = false; window.clearInterval(timer); };
  }, []);

  const online = system.cameras.filter((camera) => camera.online && camera.detectionEnabled).length;
  const inference = system.detectors.length > 0 ? system.detectors.reduce((total, detector) => total + detector.inferenceMs, 0) / system.detectors.length : 0;
  const uptimeHours = (system.uptimeSeconds || 0) / 3600;

  return <section className="app-page system-page" aria-label="System status">
    <header className="page-heading"><div><p className="section-label">Edge appliance</p><h1>System</h1><p>Live processing health for the portable desktop reference stack.</p></div><span className={`pipeline-pill ${system.status}`}>{system.status === "ready" ? "All services online" : system.status}</span></header>
    <div className="metric-grid">
      <article><span>AI cameras</span><strong>{online}/{cameras.length}</strong><small>detecting</small></article>
      <article><span>Detection load</span><strong>{(system.detectionFps || 0).toFixed(1)}</strong><small>frames/sec</small></article>
      <article><span>Inference</span><strong>{inference.toFixed(1)}</strong><small>ms average</small></article>
      <article><span>Event storage</span><strong>{system.storage ? system.storage.freeGiB.toFixed(0) : "—"}</strong><small>GiB free</small></article>
    </div>
    <div className="system-table-wrap">
      <div className="system-table-heading"><div><p className="section-label">Pipelines</p><h2>Camera processing</h2></div><span>Frigate {system.version || "starting"} · {uptimeHours.toFixed(1)}h uptime</span></div>
      <div className="system-table" role="table" aria-label="Camera processing status">
        <div className="system-row system-row-head" role="row"><span role="columnheader">Camera</span><span role="columnheader">Input</span><span role="columnheader">Processed</span><span role="columnheader">AI load</span><span role="columnheader">Dropped</span><span role="columnheader">Status</span></div>
        {system.cameras.map((camera) => <div className="system-row" role="row" key={camera.id}><strong role="rowheader">{names.get(camera.id) || camera.id}</strong><span role="cell">{camera.cameraFps.toFixed(1)} FPS</span><span role="cell">{camera.processFps.toFixed(1)} FPS</span><span role="cell">{camera.detectionFps.toFixed(1)} FPS</span><span role="cell">{camera.skippedFps.toFixed(1)}</span><b role="cell" className={camera.online && camera.detectionEnabled ? "healthy" : "degraded"}>{camera.online && camera.detectionEnabled ? "Online" : "Check"}</b></div>)}
      </div>
    </div>
    <div className="migration-note"><strong>Portable by design</strong><p>Camera IDs, event APIs, retention and the web application are hardware-neutral. Moving later only replaces the Frigate detector stanza and deployment device mapping.</p></div>
  </section>;
}
