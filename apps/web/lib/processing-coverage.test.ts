import assert from "node:assert/strict";
import test from "node:test";
import { recordingCoverage, interiorGaps, clampRanges, localEpoch, localInput, mergeRanges, rangeSeconds, subtractRanges } from "./processing-coverage.ts";

test("merges adjacent detector observations without hiding real gaps", () => {
  assert.deepEqual(mergeRanges([
    { start: 30, end: 40 }, { start: 0, end: 10 }, { start: 11, end: 20 },
  ], 1), [{ start: 0, end: 20 }, { start: 30, end: 40 }]);
});

test("consolidates short processed islands into one practical recovery window", () => {
  const gaps = subtractRanges([{ start: 0, end: 10_000 }], [{ start: 4_000, end: 4_120 }]);
  assert.deepEqual(mergeRanges(gaps, 5 * 60), [{ start: 0, end: 10_000 }]);
});

test("subtracts processed and scheduled time from retained NVR ranges", () => {
  assert.deepEqual(subtractRanges(
    [{ start: 0, end: 100 }, { start: 200, end: 300 }],
    [{ start: 20, end: 40 }, { start: 35, end: 80 }, { start: 220, end: 260 }],
  ), [
    { start: 0, end: 20 }, { start: 80, end: 100 },
    { start: 200, end: 220 }, { start: 260, end: 300 },
  ]);
});

test("clamps coverage to the selected day and counts its union", () => {
  const result = clampRanges([{ start: -5, end: 30 }, { start: 20, end: 110 }], 0, 100);
  assert.deepEqual(result, [{ start: 0, end: 100 }]);
  assert.equal(rangeSeconds(result), 100);
});

test("round trips local recorder timestamps in the configured zone", () => {
  for (const timeZone of ["UTC", "Asia/Tokyo", "America/New_York"]) {
    const epoch = localEpoch("2026-08-18T22:15:00", timeZone);
    assert.equal(localInput(epoch, timeZone), "2026-08-18T22:15:00");
  }
  assert.equal(localEpoch("2026-08-18 22:15:00", "UTC"), Date.UTC(2026, 7, 18, 22, 15) / 1000);
  assert.equal(localEpoch("2026-08-18T22:15:00", "Asia/Tokyo"), Date.UTC(2026, 7, 18, 13, 15) / 1000);
  assert.equal(localEpoch("2026-08-18T22:15:00+00:00", "Asia/Tokyo"), Date.UTC(2026, 7, 18, 22, 15) / 1000);
});

test("handles daylight-saving changes", () => {
  // 2026-03-08 02:30 does not exist in New York; 01:30 on 2026-11-01 happens twice.
  assert.equal(localInput(localEpoch("2026-03-08T03:30:00", "America/New_York"), "America/New_York"), "2026-03-08T03:30:00");
  assert.equal(localEpoch("2026-07-01T12:00:00", "America/New_York"), Date.UTC(2026, 6, 1, 16) / 1000);
  assert.equal(localEpoch("2026-12-01T12:00:00", "America/New_York"), Date.UTC(2026, 11, 1, 17) / 1000);
});

test("NVR day coverage clips midnight crossings, tolerates jitter and exposes internal holes", () => {
  const day = "2026-12-20";
  const ranges = recordingCoverage([
    {start: "2026-12-19 23:50:00", end: day+" 00:10:00"},
    {start: day+" 00:10:02", end: day+" 00:11:00"},
    {start: day+" 23:59:00", end: "2026-12-21 00:10:00"},
    {start: day+" 24:61:00", end: "bad"},
  ], day);
  assert.deepEqual(ranges, [{start:0,end:660}, {start:86340,end:86400}]);
  assert.deepEqual(interiorGaps(ranges), [{start:660,end:86340}]);
});

test("gaps exclude periods before first and after last indexed file", () => {
  assert.deepEqual(interiorGaps([]), []);
  assert.deepEqual(interiorGaps([{start:300,end:400}]), []);
  assert.deepEqual(interiorGaps([{start:0,end:30},{start:89,end:120},{start:180,end:240}]), [{start:120,end:180}]);
});
