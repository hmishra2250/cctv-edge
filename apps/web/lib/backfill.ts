import { randomUUID } from "node:crypto";
import { access, mkdir, readFile, readdir, rename, writeFile } from "node:fs/promises";
import path from "node:path";

export type BackfillStatus = "pending" | "running" | "completed" | "failed" | "cancelled";

export type BackfillCameraProgress = {
  camera: string;
  status: "pending" | "discovering" | "downloading" | "assembling" | "ready";
  segmentsDownloaded: number;
  segmentsTotal: number;
  segmentsSkipped?: number;
  bytesDownloaded: number;
  replaySeconds?: number;
  startedAt?: number;
  completedAt?: number;
  elapsedSeconds?: number;
  stageElapsedSeconds?: number;
  stageProgress?: number;
  etaSeconds?: number;
  resumedCheckpoint?: boolean;
};

export type BackfillPreparation = {
  updatedAt: string;
  currentCamera: string | null;
  completedCameras: number;
  totalCameras: number;
  progress: number;
  elapsedSeconds?: number;
  etaSeconds?: number;
  analysisSeconds?: number;
  totalEtaSeconds?: number;
  estimatedCompletionAt?: string;
  cameras: BackfillCameraProgress[];
};

export type BackfillJob = {
  id: string;
  status: BackfillStatus;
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
  cancelRequestedAt?: string;
  attemptStartedAt?: string;
  archiveMode?: "all" | "motion";
  evidenceReady?: number;
  evidenceFailed?: number;
  evidenceWarning?: string;
  preparation?: BackfillPreparation;
};

export type BackfillEvent = {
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
  description: string;
};

function queueDirectory() {
  return process.env.BACKFILL_QUEUE_DIR || "/data/backfill";
}

export async function saveBackfillJob(job: BackfillJob) {
  const directory = queueDirectory();
  await mkdir(directory, { recursive: true });
  const target = path.join(directory, `${job.id}.json`);
  const temporary = path.join(directory, `.${job.id}.${randomUUID()}.tmp`);
  // The unprivileged web UID creates jobs and the host user's worker updates
  // them. The directory is local-only and job files contain no credentials;
  // a world-readable file avoids coupling the appliance to matching UIDs.
  await writeFile(temporary, JSON.stringify(job, null, 2) + "\n", { mode: 0o666 });
  await rename(temporary, target);
  return job;
}

export async function getBackfillJob(id: string) {
  if (!/^[a-z0-9-]+$/i.test(id)) return null;
  try {
    return JSON.parse(await readFile(path.join(queueDirectory(), `${id}.json`), "utf8")) as BackfillJob;
  } catch {
    return null;
  }
}

export async function updateBackfillJob(id: string, update: (job: BackfillJob) => BackfillJob) {
  const job = await getBackfillJob(id);
  if (!job) return null;
  return saveBackfillJob(update(job));
}

export async function createBackfillJob(input: Pick<BackfillJob, "mode" | "cameras" | "start" | "end">) {
  const now = new Date().toISOString();
  return saveBackfillJob({
    id: `${Date.now().toString(36)}-${randomUUID().slice(0, 8)}`,
    status: "pending",
    progress: 0,
    createdAt: now,
    updatedAt: now,
    ...input,
  });
}

export async function listBackfillJobs() {
  const directory = queueDirectory();
  await mkdir(directory, { recursive: true });
  const files = (await readdir(directory)).filter((name) => /^[a-z0-9-]+\.json$/i.test(name));
  const jobs = await Promise.all(files.map(async (name) => {
    try {
      return JSON.parse(await readFile(path.join(directory, name), "utf8")) as BackfillJob;
    } catch {
      return null;
    }
  }));
  const valid = jobs.filter((job): job is BackfillJob => Boolean(
    job
    && typeof job.id === "string"
    && typeof job.status === "string"
    && Array.isArray(job.cameras)
    && typeof job.start === "string"
    && typeof job.end === "string"
    && typeof job.createdAt === "string",
  ));
  const enriched = await Promise.all(valid.map(async (job) => {
    try {
      const preparation = JSON.parse(await readFile(path.join(directory, `${job.id}.progress.json`), "utf8")) as BackfillPreparation;
      return { ...job, preparation };
    } catch {
      return job;
    }
  }));
  return enriched.sort((left, right) => right.createdAt.localeCompare(left.createdAt));
}

export async function listBackfillEvents({
  after = 0, before = Number.POSITIVE_INFINITY, checkMedia = true,
}: { after?: number; before?: number; checkMedia?: boolean } = {}) {
  const directory = queueDirectory();
  await mkdir(directory, { recursive: true });
  const files = (await readdir(directory)).filter((name) => /^[a-z0-9-]+\.events\.json$/i.test(name));
  const groups = await Promise.all(files.map(async (name) => {
    try {
      const value = JSON.parse(await readFile(path.join(directory, name), "utf8"));
      return Array.isArray(value) ? value as BackfillEvent[] : [];
    } catch {
      return [];
    }
  }));
  const unique = new Map<string, BackfillEvent>();
  for (const group of groups) for (const event of group) {
    if (!event?.id || !event.camera || !event.label || !(event.startTime > 0)) continue;
    // Include the adjacent second until rounded-time duplicates have been resolved.
    if (event.startTime < after - 1 || event.startTime >= before + 1) continue;
    const key = `${event.camera}:${event.label}:${Math.round(event.startTime)}`;
    const previous = unique.get(key);
    if (!previous || (event.score || 0) > (previous.score || 0)) unique.set(key, event);
  }
  const selected = [...unique.values()].filter(event => event.startTime >= after && event.startTime < before);
  if (!selected.length) return [];
  if (!checkMedia) return selected.map(event => ({ ...event, hasClip: false, hasSnapshot: false }));
  const mediaRoot = path.join(directory, "media");
  const mediaDirectories = new Set(await readdir(mediaRoot).catch(() => []));
  return Promise.all(selected.map(async (event) => {
    if (!mediaDirectories.has(event.id)) return { ...event, hasClip: false, hasSnapshot: false };
    const media = path.join(mediaRoot, event.id);
    const [hasClip, hasSnapshot] = await Promise.all([
      access(path.join(media, "clip.mp4")).then(() => true, () => false),
      access(path.join(media, "snapshot.jpg")).then(() => true, () => false),
    ]);
    return { ...event, hasClip, hasSnapshot };
  }));
}

export async function listPlayableEvidenceIds(ids: string[]) {
  const mediaRoot = path.join(queueDirectory(), "media");
  const mediaDirectories = new Set(await readdir(mediaRoot).catch(() => []));
  const candidates = [...new Set(ids)].filter((id) => mediaDirectories.has(id));
  const playable = await Promise.all(candidates.map(async (id) =>
    access(path.join(mediaRoot, id, "clip.mp4")).then(() => id, () => null)
  ));
  return new Set(playable.filter((id): id is string => Boolean(id)));
}
