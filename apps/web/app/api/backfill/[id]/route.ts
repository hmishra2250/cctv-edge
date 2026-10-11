import { NextResponse, type NextRequest } from "next/server";
import { createBackfillJob, getBackfillJob, updateBackfillJob } from "@/lib/backfill";
import { authenticated } from "@/lib/session";

export const dynamic = "force-dynamic";

type Context = { params: Promise<{ id: string }> };

export async function POST(request: NextRequest, context: Context) {
  if (!authenticated(request)) return NextResponse.json({ error: "Authentication required" }, { status: 401 });
  const { id } = await context.params;
  const body = await request.json().catch(() => null) as { action?: unknown } | null;
  const job = await getBackfillJob(id);
  if (!job) return NextResponse.json({ error: "Backfill job not found" }, { status: 404 });

  if (body?.action === "cancel") {
    if (job.status !== "pending" && job.status !== "running") {
      return NextResponse.json({ error: "Only pending or running jobs can be cancelled" }, { status: 409 });
    }
    const now = new Date().toISOString();
    const updated = await updateBackfillJob(id, (current) => ({
      ...current,
      status: current.status === "pending" ? "cancelled" : "running",
      phase: current.status === "pending" ? "cancelled" : "cancelling",
      cancelRequestedAt: now,
      updatedAt: now,
    }));
    return NextResponse.json({ job: updated });
  }

  if (body?.action === "resume") {
    if (job.status !== "cancelled" && job.status !== "failed") {
      return NextResponse.json({ error: "Only cancelled or failed jobs can be resumed" }, { status: 409 });
    }
    const now = new Date().toISOString();
    const updated = await updateBackfillJob(id, (current) => {
      const next = {
        ...current,
        status: "pending" as const,
        phase: "waiting" as const,
        progress: 0,
        events: 0,
        updatedAt: now,
      };
      delete next.cancelRequestedAt;
      delete next.error;
      delete next.nextAttemptAt;
      return next;
    });
    return NextResponse.json({ job: updated });
  }

  if (body?.action === "rerun") {
    if (job.status !== "completed") return NextResponse.json({ error: "Only completed jobs can be run again" }, { status: 409 });
    const created = await createBackfillJob({ mode: job.mode, cameras: job.cameras, start: job.start, end: job.end });
    if (job.archiveMode) {
      created.archiveMode = job.archiveMode;
      await updateBackfillJob(created.id, () => created);
    }
    return NextResponse.json({ job: created }, { status: 202 });
  }

  return NextResponse.json({ error: "Unknown backfill action" }, { status: 400 });
}
