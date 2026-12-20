import { zonedSecondOfDay } from "./time-zone.ts";

export type ReviewEvent = {
  startTime: number;
  endTime: number | null;
  label: string;
  zones: readonly string[];
  hasClip: boolean;
  hasSnapshot: boolean;
};
export type ReviewFilter = {
  zone: string;
  afterHours: boolean;
  startsAt: string;
  endsAt: string;
  personSeconds: number;
  evidence: "all" | "clip" | "snapshot" | "either" | "pending";
};
export const DEFAULT_REVIEW: ReviewFilter = {
  zone: "", afterHours: false, startsAt: "22:00", endsAt: "06:00", personSeconds: 0, evidence: "all",
};

function clock(value: string) {
  if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(value)) return null;
  const [hour, minute] = value.split(":").map(Number);
  return hour * 3600 + minute * 60;
}

export function validReviewHours(filter: ReviewFilter) {
  const start = clock(filter.startsAt), end = clock(filter.endsAt);
  return start !== null && end !== null && start !== end;
}

/** After-hours uses the observed track start. Dwell is a completed track's duration. */
export function matchesReview(event: ReviewEvent, filter: ReviewFilter, timeZone: string) {
  if (filter.zone && !event.zones?.includes(filter.zone)) return false;
  if (filter.evidence === "clip" && !event.hasClip) return false;
  if (filter.evidence === "snapshot" && !event.hasSnapshot) return false;
  if (filter.evidence === "either" && !event.hasClip && !event.hasSnapshot) return false;
  if (filter.evidence === "pending" && (event.hasClip || event.hasSnapshot)) return false;
  if (filter.personSeconds > 0 && (!Number.isFinite(event.startTime) || event.startTime <= 0 || event.label !== "person" || event.endTime === null ||
      !Number.isFinite(event.endTime) || event.endTime - event.startTime < filter.personSeconds)) return false;
  if (filter.afterHours) {
    if (!validReviewHours(filter) || !Number.isFinite(event.startTime) || event.startTime <= 0) return false;
    const start = clock(filter.startsAt)!, end = clock(filter.endsAt)!;
    const at = zonedSecondOfDay(event.startTime * 1000, timeZone);
    if (start < end ? at < start || at >= end : at < start && at >= end) return false;
  }
  return true;
}


// Only the fields needed by the offline incident queue leave the browser.
export function reviewRow(event: ReviewEvent & { id: string; camera: string; score: number | null; falsePositive?: boolean }) {
  return {
    id: event.id, camera: event.camera, label: event.label,
    start_time: event.startTime, end_time: event.endTime, top_score: event.score,
    entered_zones: event.zones ?? [], false_positive: event.falsePositive === true,
  };
}
