import { zonedDateTime, zonedEpochMs } from "./time-zone.ts";

export type NumericRange = { start: number; end: number };

export function mergeRanges(ranges: NumericRange[], toleranceSeconds = 0) {
  const ordered = ranges
    .filter((range) => Number.isFinite(range.start) && Number.isFinite(range.end) && range.end > range.start)
    .sort((left, right) => left.start - right.start || left.end - right.end);
  const merged: NumericRange[] = [];
  for (const range of ordered) {
    const previous = merged.at(-1);
    if (previous && range.start <= previous.end + toleranceSeconds) previous.end = Math.max(previous.end, range.end);
    else merged.push({ ...range });
  }
  return merged;
}

export function clampRanges(ranges: NumericRange[], start: number, end: number) {
  return mergeRanges(ranges.map((range) => ({
    start: Math.max(start, range.start),
    end: Math.min(end, range.end),
  })));
}

export function subtractRanges(available: NumericRange[], covered: NumericRange[]) {
  const masks = mergeRanges(covered);
  const gaps: NumericRange[] = [];
  for (const source of mergeRanges(available)) {
    let cursor = source.start;
    for (const mask of masks) {
      if (mask.end <= cursor) continue;
      if (mask.start >= source.end) break;
      if (mask.start > cursor) gaps.push({ start: cursor, end: Math.min(mask.start, source.end) });
      cursor = Math.max(cursor, mask.end);
      if (cursor >= source.end) break;
    }
    if (cursor < source.end) gaps.push({ start: cursor, end: source.end });
  }
  return gaps;
}

export function rangeSeconds(ranges: NumericRange[]) {
  return mergeRanges(ranges).reduce((total, range) => total + range.end - range.start, 0);
}

// NVR-local "YYYY-MM-DD HH:MM:SS" (or ISO with an offset) to epoch seconds.
export function localEpoch(value: string, timeZone: string) {
  return zonedEpochMs(value, timeZone) / 1000;
}

// Epoch seconds to NVR-local "YYYY-MM-DDTHH:MM:SS".
export function localInput(epochSeconds: number, timeZone: string) {
  return zonedDateTime(epochSeconds * 1000, timeZone, "T");
}

// The timeline uses local clock seconds, including clips spanning midnight.
export function recordingCoverage(items: { start: string; end: string }[], date: string) {
  function second(value: string) {
    const match = /^(\d{4}-\d\d-\d\d)[ T]([01]\d|2[0-3]):([0-5]\d):([0-5]\d)$/.exec(value);
    if (!match) return NaN;
    if (match[1] !== date) return match[1] < date ? 0 : 86400;
    return Number(match[2]) * 3600 + Number(match[3]) * 60 + Number(match[4]);
  }
  return mergeRanges(items.map(item => ({start: second(item.start), end: second(item.end)})), 2);
}

export function interiorGaps(coverage: NumericRange[]) {
  if (coverage.length < 2) return [];
  return subtractRanges([{start: coverage[0].start, end: coverage[coverage.length - 1].end}], coverage)
    .filter(gap => gap.end - gap.start >= 60);
}
