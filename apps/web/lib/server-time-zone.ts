let cached: string | undefined;

// The NVR's time zone from TIME_ZONE (an IANA name such as Europe/Berlin).
// Defaults to UTC; an unknown name also falls back to UTC with a warning.
export function configuredTimeZone() {
  if (cached) return cached;
  const value = process.env.TIME_ZONE || "UTC";
  try {
    new Intl.DateTimeFormat("en-US", { timeZone: value });
    cached = value;
  } catch {
    console.error(`Unknown TIME_ZONE ${JSON.stringify(value)}; using UTC`);
    cached = "UTC";
  }
  return cached;
}
