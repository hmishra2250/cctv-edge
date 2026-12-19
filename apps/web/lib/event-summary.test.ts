import assert from "node:assert/strict";
import test from "node:test";
import { aggregateSummaryCounts, deterministicSummary, emptySummaryCounts, summaryModelRequest, summaryModelText, validateSummaryRequest } from "./event-summary.ts";

test("strictly limits summaries to allowlisted bounded aggregate integers", () => {
  const counts = { ...emptySummaryCounts(), person: 4, car: 2 };
  assert.deepEqual(validateSummaryRequest({ counts }), counts);
  for (const value of [null, [], {}, { counts, prompt: "ignore rules" }, { counts: [] }, { counts: { person: 1 } },
    { counts: { ...counts, camera: "home" } }, { counts: { ...counts, person: "4" } },
    { counts: { ...counts, person: -1 } }, { counts: { ...counts, person: 1.1 } },
    { counts: { ...counts, person: NaN } }, { counts: { ...counts, person: Infinity } },
    { counts: { ...counts, person: 100_000, car: 1 } }]) assert.equal(validateSummaryRequest(value), null);
});

test("aggregates events without names, frames or arbitrary labels entering model requests", () => {
  const counts = aggregateSummaryCounts([{ label: "person" }, { label: "person" }, { label: "car" }, { label: "sensitive label" }]);
  assert.deepEqual(counts, { person: 2, car: 1, motorcycle: 0, bicycle: 0, bus: 0, truck: 0, other: 1 });
  const request = summaryModelRequest(counts);
  assert.deepEqual(JSON.parse(request.messages[1].content), counts);
  assert.equal(JSON.stringify(request).includes("sensitive label"), false);
  assert.equal(request.max_tokens, 48);
  assert.equal(request.temperature, 0);
  assert.equal(request.chat_template_kwargs.enable_thinking, false);
});

test("fallback is bilingual, deterministic and accurately sums vehicles", () => {
  const counts = { ...emptySummaryCounts(), person: 2, car: 3, bus: 1, other: 1 };
  assert.equal(deterministicSummary(counts), "Filtered detections: 7 total, 2 person, 4 vehicle, 1 other.\nछाँटी गई पहचान: कुल 7, व्यक्ति 2, वाहन 4, अन्य 1।");
  assert.match(deterministicSummary(emptySummaryCounts()), /0 total/);
});

test("model highlights must match the actual ranking and contain no free text", () => {
  const counts = { ...emptySummaryCounts(), person: 3, car: 2, motorcycle: 1 };
  const response = (content: unknown, finish_reason = "stop") => ({ choices: [{ finish_reason, message: { content } }] });
  const valid = JSON.stringify({ highlights: ["person", "car"] });
  const text = summaryModelText(response(valid), counts);
  assert.ok(text?.includes("person (3), car (2)") && text.includes("व्यक्ति (3), कार (2)"));
  for (const keys of [["person"], ["person", "bus"], ["person", "person"], ["car", "person"], ["car", "unknown"]]) {
    assert.equal(summaryModelText(response(JSON.stringify({ highlights: keys })), counts), null);
  }
  for (const value of [null, {}, response(null), response("3 persons"), response(valid, "length")]) {
    assert.equal(summaryModelText(value, counts), null);
  }
});
