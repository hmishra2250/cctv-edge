import { reviewRow } from "./review-filter.ts";
import assert from "node:assert/strict";
import { test } from "node:test";
import { DEFAULT_REVIEW, matchesReview, validReviewHours, type ReviewEvent } from "./review-filter.ts";

const event: ReviewEvent = { startTime: Date.parse("2026-12-19T17:00:00Z") / 1000, endTime: Date.parse("2026-12-19T17:02:00Z") / 1000,
  label: "person", zones: ["shop"], hasClip: true, hasSnapshot: false };

test("overnight window uses the site clock and excludes its ending boundary", () => {
  const filter = { ...DEFAULT_REVIEW, afterHours: true };
  assert.equal(matchesReview(event, filter, "Asia/Kolkata"), true); // 22:30
  assert.equal(matchesReview(event, filter, "UTC"), false);
  for (const [time, expected] of [["16:30", true], ["00:29", true], ["00:30", false], ["16:29", false]] as const) {
    assert.equal(matchesReview({ ...event, startTime: Date.parse(`2026-12-20T${time}:00Z`) / 1000 }, filter, "Asia/Kolkata"), expected);
  }
});

test("daytime windows are start-inclusive and reject invalid or empty intervals", () => {
  const filter = { ...DEFAULT_REVIEW, afterHours: true, startsAt: "17:00", endsAt: "18:00" };
  assert(matchesReview(event, filter, "UTC"));
  assert(!matchesReview({ ...event, startTime: event.startTime + 3600 }, filter, "UTC"));
  for (const value of ["", "24:00", "17:60", "17:00"]) {
    const invalid = { ...filter, endsAt: value };
    assert(!validReviewHours(invalid));
    assert(!matchesReview(event, invalid, "UTC"));
  }
});

test("long person observations require completed durations and exact threshold", () => {
  const filter = { ...DEFAULT_REVIEW, personSeconds: 120 };
  assert(matchesReview(event, filter, "UTC"));
  for (const change of [{ endTime: null }, { endTime: event.startTime + 119 }, { label: "car" }, { endTime: Number.NaN }, { startTime: Number.NaN }]) {
    assert(!matchesReview({ ...event, ...change }, filter, "UTC"));
  }
});

test("zone and evidence constraints combine without changing input", () => {
  assert(matchesReview(event, DEFAULT_REVIEW, "UTC"));
  assert(matchesReview(event, { ...DEFAULT_REVIEW, zone: "shop", evidence: "clip" }, "UTC"));
  assert(!matchesReview(event, { ...DEFAULT_REVIEW, zone: "street" }, "UTC"));
  assert(!matchesReview(event, { ...DEFAULT_REVIEW, evidence: "snapshot" }, "UTC"));
  assert(matchesReview(event, { ...DEFAULT_REVIEW, evidence: "either" }, "UTC"));
  assert(!matchesReview(event, { ...DEFAULT_REVIEW, evidence: "pending" }, "UTC"));
  assert(matchesReview({ ...event, hasClip: false }, { ...DEFAULT_REVIEW, evidence: "pending" }, "UTC"));
  assert.equal(event.zones[0], "shop");
});


test("both occurrences of a repeated local hour match on daylight-saving rollback", () => {
  const filter = { ...DEFAULT_REVIEW, afterHours: true, startsAt: "01:00", endsAt: "02:00" };
  for (const instant of ["2026-11-01T05:30:00Z", "2026-11-01T06:30:00Z"]) {
    assert(matchesReview({ ...event, startTime: Date.parse(instant)/1000 }, filter, "America/New_York"));
  }
});

test("offline review exports exactly the policy fields and preserves false positives", () => {
  const input = { id: "test", camera: "door", label: "person", startTime: 11, endTime: 12, score: .8,
    zones: ["entry"], hasClip: true, hasSnapshot: false, falsePositive: true, description: "private", subLabel: "private" };
  assert.deepEqual(reviewRow(input), { id: "test", camera: "door", label: "person", start_time: 11,
    end_time: 12, top_score: .8, entered_zones: ["entry"], false_positive: true });
});
