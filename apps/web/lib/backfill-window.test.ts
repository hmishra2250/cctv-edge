import test from "node:test";
import assert from "node:assert/strict";
import { mkdir, mkdtemp, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { listBackfillEvents } from "./backfill.ts";

test("backfill bounds preserve deduplication across midnight and only inspect selected evidence", async (t) => {
  const dir = await mkdtemp(path.join(os.tmpdir(),"edge-events-"));
  const previous = process.env.BACKFILL_QUEUE_DIR;
  process.env.BACKFILL_QUEUE_DIR = dir;
  t.after(async () => {
    if (previous === undefined) delete process.env.BACKFILL_QUEUE_DIR;
    else process.env.BACKFILL_QUEUE_DIR = previous;
    await rm(dir, { recursive:true, force:true });
  });
  const event = { camera:"door", label:"person", score:.8 };
  const entries = [
    { ...event, id:"old", startTime:10 },
    { ...event, id:"before", startTime:99.9, score:.9 },
    { ...event, id:"duplicate", startTime:100.1 },
    { ...event, id:"middle", startTime:130 },
    { ...event, id:"end", startTime:150 },
  ];
  await writeFile(path.join(dir,"fixture.events.json"),JSON.stringify(entries));
  await mkdir(path.join(dir,"media","middle"),{recursive:true});
  await writeFile(path.join(dir,"media","middle","clip.mp4"),"fixture");
  const all = await listBackfillEvents();
  const selected = await listBackfillEvents({ after:100, before:150 });
  assert.deepEqual(selected,all.filter(e=>e.startTime>=100 && e.startTime<150));
  assert.deepEqual(selected.map(e=>e.id),["middle"]);
  assert.equal(selected[0].hasClip,true);
  assert.equal(selected[0].hasSnapshot,false);
  assert.deepEqual(await listBackfillEvents({after:200}),[]);
  const metadata = await listBackfillEvents({ checkMedia:false });
  assert.deepEqual(metadata.map(e=>e.id),all.map(e=>e.id));
  assert.ok(metadata.every(e=>!e.hasClip && !e.hasSnapshot));
});
