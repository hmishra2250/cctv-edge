// Wall-clock helpers for the NVR's time zone. The recorder searches and names
// its archive in local time, so the app converts between that local time and
// epoch seconds with the zone set by TIME_ZONE (an IANA name; default UTC).
// These helpers are pure so client components can use them too.

const formatters = new Map<string, Intl.DateTimeFormat>();
const pad = (value: number, width = 2) => String(value).padStart(width, "0");

function formatter(timeZone: string) {
  let value = formatters.get(timeZone);
  if (!value) {
    value = new Intl.DateTimeFormat("en-US", {
      timeZone, hourCycle: "h23",
      year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit",
    });
    formatters.set(timeZone, value);
  }
  return value;
}

export function zonedParts(epochMs: number, timeZone: string) {
  const values: Record<string, number> = {};
  for (const part of formatter(timeZone).formatToParts(new Date(epochMs))) {
    if (part.type !== "literal") values[part.type] = Number(part.value);
  }
  return { year: values.year, month: values.month, day: values.day, hour: values.hour % 24, minute: values.minute, second: values.second };
}

/** "YYYY-MM-DD" for an instant, in the given zone. */
export function zonedDate(epochMs: number, timeZone: string) {
  const parts = zonedParts(epochMs, timeZone);
  return `${pad(parts.year, 4)}-${pad(parts.month)}-${pad(parts.day)}`;
}

/** "YYYY-MM-DD HH:MM:SS" for an instant, in the given zone. */
export function zonedDateTime(epochMs: number, timeZone: string, separator = " ") {
  const parts = zonedParts(epochMs, timeZone);
  return `${zonedDate(epochMs, timeZone)}${separator}${pad(parts.hour)}:${pad(parts.minute)}:${pad(parts.second)}`;
}

/** "HH:MM:SS" for an instant, in the given zone. */
export function zonedClock(epochMs: number, timeZone: string) {
  return zonedDateTime(epochMs, timeZone).slice(11);
}

/** Seconds since local midnight for an instant, in the given zone. */
export function zonedSecondOfDay(epochMs: number, timeZone: string) {
  const parts = zonedParts(epochMs, timeZone);
  return parts.hour * 3600 + parts.minute * 60 + parts.second;
}

function offsetMs(epochMs: number, timeZone: string) {
  const parts = zonedParts(epochMs, timeZone);
  const wall = Date.UTC(parts.year, parts.month - 1, parts.day, parts.hour, parts.minute, parts.second);
  return wall - Math.floor(epochMs / 1000) * 1000;
}

/**
 * Epoch milliseconds for a local time "YYYY-MM-DD[T ]HH:MM[:SS[.fff]]" in the
 * given zone. A value that ends in Z or an explicit offset is parsed as is.
 * Returns NaN for anything else.
 */
export function zonedEpochMs(value: string, timeZone: string) {
  const normalized = value.trim().replace(" ", "T");
  if (/(?:Z|[+-]\d{2}:?\d{2})$/.test(normalized)) return Date.parse(normalized);
  const match = normalized.match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2})(?:\.(\d{1,6}))?)?$/);
  if (!match) return Number.NaN;
  const [, year, month, day, hour, minute, second = "0", fraction = "0"] = match;
  const wall = Date.UTC(Number(year), Number(month) - 1, Number(day), Number(hour), Number(minute), Number(second))
    + Math.floor(Number(`0.${fraction}`) * 1000);
  // Two passes settle the offset for times next to a daylight-saving change.
  const first = wall - offsetMs(wall, timeZone);
  return wall - offsetMs(first, timeZone);
}
