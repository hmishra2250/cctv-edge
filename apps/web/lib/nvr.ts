import { createHash, randomBytes } from "node:crypto";
import { request as httpRequest } from "node:http";
import { configuredTimeZone } from "@/lib/server-time-zone";
import { zonedDate } from "@/lib/time-zone";

export type Recording = {
  start: string;
  end: string;
  kind: "continuous" | "event" | "other";
  events: string[];
};

type DigestChallenge = Record<string, string>;

function md5(value: string) {
  return createHash("md5").update(value).digest("hex");
}

function parseChallenge(header: string): DigestChallenge {
  const values: DigestChallenge = {};
  const input = header.replace(/^Digest\s+/i, "");
  for (const match of input.matchAll(/([a-z0-9_-]+)=(?:"([^"]*)"|([^,\s]+))/gi)) {
    values[match[1].toLowerCase()] = match[2] ?? match[3];
  }
  return values;
}

function requestOnce(url: URL, authorization?: string): Promise<{ status: number; headers: Record<string, string | string[] | undefined>; body: string }> {
  return new Promise((resolve, reject) => {
    const request = httpRequest(url, { headers: authorization ? { Authorization: authorization } : undefined }, (response) => {
      const chunks: Buffer[] = [];
      response.on("data", (chunk) => chunks.push(Buffer.from(chunk)));
      response.on("end", () => resolve({ status: response.statusCode || 0, headers: response.headers, body: Buffer.concat(chunks).toString("utf8") }));
    });
    request.setTimeout(12_000, () => request.destroy(new Error("NVR request timed out")));
    request.on("error", reject);
    request.end();
  });
}

export async function nvrGet(path: string) {
  const host = process.env.NVR_HOST;
  const username = process.env.NVR_USERNAME || process.env.CCTV_USERNAME;
  const password = process.env.NVR_PASSWORD || process.env.CCTV_PASSWORD;
  if (!host || !username || !password) throw new Error("NVR connection is not configured");

  const url = new URL(path, `http://${host}`);
  const challengeResponse = await requestOnce(url);
  const challengeHeader = challengeResponse.headers["www-authenticate"];
  const header = Array.isArray(challengeHeader) ? challengeHeader[0] : challengeHeader;
  if (challengeResponse.status !== 401 || !header) {
    if (challengeResponse.status >= 200 && challengeResponse.status < 300) return challengeResponse.body;
    throw new Error(`NVR authentication challenge failed (${challengeResponse.status})`);
  }

  const challenge = parseChallenge(header);
  const qop = challenge.qop?.split(",").map((value) => value.trim()).find((value) => value === "auth") || "auth";
  const uri = `${url.pathname}${url.search}`;
  const nc = "00000001";
  const cnonce = randomBytes(8).toString("hex");
  const response = md5([md5(`${username}:${challenge.realm}:${password}`), challenge.nonce, nc, cnonce, qop, md5(`GET:${uri}`)].join(":"));
  const parts = [
    `username="${username}"`, `realm="${challenge.realm}"`, `nonce="${challenge.nonce}"`,
    `uri="${uri}"`, `response="${response}"`, `qop=${qop}`, `nc=${nc}`, `cnonce="${cnonce}"`,
  ];
  if (challenge.opaque) parts.push(`opaque="${challenge.opaque}"`);

  const result = await requestOnce(url, `Digest ${parts.join(", ")}`);
  if (result.status < 200 || result.status >= 300) {
    const action = url.searchParams.get("action") || url.pathname;
    const reason = result.body.replace(/\s+/g, " ").trim().slice(0, 80);
    throw new Error(`NVR request failed (${result.status}) during ${action}${reason ? `: ${reason}` : ""}`);
  }
  return result.body;
}

function apiPath(action: string, params: Record<string, string> = {}) {
  // URLSearchParams encodes spaces as '+'. This firmware accepts that request
  // but ignores its time filter. encodeURIComponent produces the required %20.
  const query = Object.entries({ action, ...params })
    .map(([key, value]) => `${encodeURIComponent(key)}=${encodeURIComponent(value)}`)
    .join("&");
  return `/cgi-bin/mediaFileFind.cgi?${query}`;
}

function parseItems(body: string): Recording[] {
  const items = new Map<number, Record<string, string | string[]>>();
  for (const line of body.split(/\r?\n/)) {
    const match = line.match(/^items\[(\d+)]\.([^=]+)=(.*)$/);
    if (!match) continue;
    const index = Number(match[1]);
    const key = match[2];
    const item = items.get(index) || {};
    if (key.startsWith("Events[")) {
      const events = (item.events as string[] | undefined) || [];
      events.push(match[3]);
      item.events = events;
    } else item[key] = match[3];
    items.set(index, item);
  }

  return [...items.values()].flatMap((item) => {
    const start = item.StartTime;
    const end = item.EndTime;
    if (typeof start !== "string" || typeof end !== "string") return [];
    const flags = typeof item["Flags[0]"] === "string" ? item["Flags[0]"] : "";
    return [{
      start,
      end,
      kind: flags === "Timing" ? "continuous" as const : flags === "Event" ? "event" as const : "other" as const,
      events: (item.events as string[] | undefined) || [],
    }];
  });
}

export async function findRecordings(channel: number, start: string, end: string, limit = 1500) {
  const factory = await nvrGet(apiPath("factory.create"));
  const handle = factory.match(/result=(\d+)/)?.[1];
  if (!handle) throw new Error("NVR did not create a recording finder");

  try {
    const started = await nvrGet(apiPath("findFile", {
      object: handle,
      "condition.Channel": String(channel),
      "condition.StartTime": start,
      "condition.EndTime": end,
    }));
    if (!started.startsWith("OK")) throw new Error("NVR rejected the recording search");

    const recordings: Recording[] = [];
    while (recordings.length < limit) {
      const count = Math.min(100, limit - recordings.length);
      const batch = await nvrGet(apiPath("findNextFile", { object: handle, count: String(count) }));
      const found = Number(batch.match(/^found=(\d+)/m)?.[1] || 0);
      const page = parseItems(batch);
      if (found > 0 && !page.length) throw new Error("Recorder returned an unreadable index page");
      recordings.push(...page);
      if (found === 0) break;
    }
    return recordings;
  } finally {
    await nvrGet(apiPath("close", { object: handle })).catch(() => undefined);
    await nvrGet(apiPath("destroy", { object: handle })).catch(() => undefined);
  }
}

export async function findDayRecordings(channel: number, date: string) {
  // One finder can paginate the entire day. Splitting today into future
  // two-hour windows makes this firmware reject the first window whose start
  // time has not happened yet, which incorrectly marks the whole index down.
  return findRecordings(channel, `${date} 00:00:00`, `${date} 23:59:59`, 5000)
    .then((recordings) => recordings.sort((left, right) => left.start.localeCompare(right.start)));
}

const bounds = new Map<number, Promise<string | null>>();

// This NVR exposes a single media finder per authenticated account. Browser
// reloads and quick camera changes can otherwise overlap finder handles and
// make a healthy archive look unavailable. Keep all finder work in one queue.
let finderQueue: Promise<void> = Promise.resolve();

export function withNvrFinder<T>(operation: () => Promise<T>) {
  const result = finderQueue.then(operation, operation);
  finderQueue = result.then(() => undefined, () => undefined);
  return result;
}

export function earliestRecording(channel: number) {
  let result = bounds.get(channel);
  if (!result) {
    const today = zonedDate(Date.now(), configuredTimeZone());
    result = findRecordings(channel, "2000-01-01 00:00:00", `${today} 23:59:59`, 1).then((recordings) => recordings[0]?.start || null);
    bounds.set(channel, result);
  }
  return result;
}
