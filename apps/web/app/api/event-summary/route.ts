import { NextResponse, type NextRequest } from "next/server";
import { authenticated } from "@/lib/session";
import { requestOrigin } from "@/lib/request-origin";
import { deterministicSummary, summaryModelRequest, summaryModelText, validateSummaryRequest, type EventSummary, type SummaryCounts } from "@/lib/event-summary";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";
const ENDPOINT = "http://127.0.0.1:18088/v1/chat/completions";
const cache = new Map<string, { expires: number; result: EventSummary }>();
let inFlight = false;
let nextAttempt = 0;

function response(body: unknown, status = 200) {
  return NextResponse.json(body, { status, headers: { "Cache-Control": "private, no-store" } });
}

async function boundedText(body: ReadableStream<Uint8Array> | null, limit: number) {
  if (!body) throw new Error("Missing body");
  const reader = body.getReader();
  const chunks: Uint8Array[] = [];
  let length = 0;
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      length += value.length;
      if (length > limit) throw new Error("Body too large");
      chunks.push(value);
    }
    const bytes = new Uint8Array(length);
    let offset = 0;
    for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.length; }
    return new TextDecoder().decode(bytes);
  } finally { await reader.cancel().catch(() => undefined); }
}

function fallback(counts: SummaryCounts, reason: string): EventSummary {
  return { counts, text: deterministicSummary(counts), source: "deterministic", estimated: false, reason };
}

export async function POST(request: NextRequest) {
  if (!authenticated(request)) return response({ error: "Authentication required" }, 401);
  try {
    if (request.headers.get("origin") !== new URL(requestOrigin(request)).origin) return response({ error: "Same-origin request required" }, 403);
  } catch { return response({ error: "Same-origin request required" }, 403); }
  if (request.headers.get("content-type")?.split(";")[0].trim().toLowerCase() !== "application/json") return response({ error: "JSON required" }, 415);
  const body = await boundedText(request.body, 1024).then((text) => JSON.parse(text) as unknown).catch(() => null);
  const counts = validateSummaryRequest(body);
  if (!counts) return response({ error: "Provide only the seven allowed nonnegative integer detection counts, with total at most 100000" }, 400);
  if (process.env.EDGE_LOCAL_SUMMARY !== "true") return response(fallback(counts, "disabled"));
  if (Object.values(counts).every((count) => count === 0)) return response(fallback(counts, "empty"));
  const key = JSON.stringify(counts);
  const now = Date.now();
  for (const [item, entry] of cache) if (entry.expires <= now) cache.delete(item);
  const cached = cache.get(key);
  if (cached) return response(cached.result);
  if (inFlight || now < nextAttempt) return response(fallback(counts, "busy"));
  inFlight = true;
  nextAttempt = now + 10_000;
  let result = fallback(counts, "unavailable");
  try {
    const upstream = await fetch(ENDPOINT, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(summaryModelRequest(counts)), cache: "no-store", redirect: "error",
      signal: AbortSignal.timeout(12_000),
    });
    if (!upstream.ok) throw new Error("Local summary unavailable");
    const text = summaryModelText(JSON.parse(await boundedText(upstream.body, 8192)), counts);
    if (text) result = { counts, text, source: "local-model", estimated: false };
  } catch { /* The exact count summary remains available when the model is busy or offline. */ }
  finally { inFlight = false; }
  if (cache.size >= 32) cache.delete(cache.keys().next().value!);
  cache.set(key, { expires: Date.now() + 60_000, result });
  return response(result);
}
