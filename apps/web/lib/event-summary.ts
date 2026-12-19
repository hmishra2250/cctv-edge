export const SUMMARY_CATEGORIES = ["person", "car", "motorcycle", "bicycle", "bus", "truck", "other"] as const;
export type SummaryCategory = typeof SUMMARY_CATEGORIES[number];
export type SummaryCounts = Record<SummaryCategory, number>;
export type EventSummary = { text: string; counts: SummaryCounts; source: "local-model" | "deterministic"; estimated: boolean; reason?: string };

export function emptySummaryCounts(): SummaryCounts {
  return { person: 0, car: 0, motorcycle: 0, bicycle: 0, bus: 0, truck: 0, other: 0 };
}

export function aggregateSummaryCounts(events: readonly { label: string }[]): SummaryCounts {
  const counts = emptySummaryCounts();
  for (const event of events) {
    const category = SUMMARY_CATEGORIES.includes(event.label as SummaryCategory) ? event.label as SummaryCategory : "other";
    counts[category] += 1;
  }
  return counts;
}

export function validateSummaryRequest(value: unknown): SummaryCounts | null {
  if (!value || typeof value !== "object" || Array.isArray(value) || Object.keys(value).length !== 1 || !("counts" in value)) return null;
  const counts = value.counts;
  if (!counts || typeof counts !== "object" || Array.isArray(counts)) return null;
  const keys = Object.keys(counts);
  if (keys.length !== SUMMARY_CATEGORIES.length || keys.some((key) => !SUMMARY_CATEGORIES.includes(key as SummaryCategory))) return null;
  const result = emptySummaryCounts();
  for (const key of SUMMARY_CATEGORIES) {
    const count = (counts as Record<string, unknown>)[key];
    if (typeof count !== "number" || !Number.isSafeInteger(count) || count < 0 || count > 100_000) return null;
    result[key] = count;
  }
  return Object.values(result).reduce((sum, count) => sum + count, 0) <= 100_000 ? result : null;
}

export function deterministicSummary(counts: SummaryCounts): string {
  const total = Object.values(counts).reduce((sum, count) => sum + count, 0);
  const vehicles = counts.car + counts.motorcycle + counts.bicycle + counts.bus + counts.truck;
  return `Filtered detections: ${total} total, ${counts.person} person, ${vehicles} vehicle, ${counts.other} other.\nछाँटी गई पहचान: कुल ${total}, व्यक्ति ${counts.person}, वाहन ${vehicles}, अन्य ${counts.other}।`;
}

const hindi: Record<SummaryCategory, string> = {
  person: "व्यक्ति", car: "कार", motorcycle: "मोटरसाइकिल", bicycle: "साइकिल",
  bus: "बस", truck: "ट्रक", other: "अन्य",
};

export function summaryModelRequest(counts: SummaryCounts) {
  return {
    model: "edge-local", temperature: 0, max_tokens: 48, stream: false,
    response_format: { type: "json_object" },
    chat_template_kwargs: { enable_thinking: false },
    messages: [
      { role: "system", content: 'Choose the two most frequent nonzero detection categories, highest first. If only one is nonzero, choose just that one. Return JSON only, for example {"highlights":["car","person"]}. /no_think' },
      { role: "user", content: JSON.stringify(counts) },
    ],
  };
}

// Never display free-form model prose or trust model arithmetic. Category
// choices must match the leading nonzero counts, including valid ties.
export function summaryModelText(value: unknown, counts: SummaryCounts): string | null {
  if (!value || typeof value !== "object" || !("choices" in value) || !Array.isArray(value.choices)) return null;
  const choice = value.choices[0];
  const text = choice?.message?.content;
  if (choice?.finish_reason !== "stop" || typeof text !== "string" || text.length > 256) return null;
  try {
    const keys = JSON.parse(text)?.highlights;
    const top = Object.values(counts).filter(n => n > 0).sort((a, b) => b - a).slice(0, 2);
    if (!top.length || !Array.isArray(keys) || keys.length !== top.length || new Set(keys).size !== keys.length) return null;
    if (!keys.every((key, i) => SUMMARY_CATEGORIES.includes(key) && counts[key as SummaryCategory] === top[i])) return null;
    const highlight = (keys as SummaryCategory[]).map(k => k + " (" + counts[k] + ")").join(", ");
    const translated = (keys as SummaryCategory[]).map(k => hindi[k] + " (" + counts[k] + ")").join(", ");
    return deterministicSummary(counts) + "\nMost frequent detections · " + highlight + "\nसबसे अधिक पहचान · " + translated;
  } catch { return null; }
}
