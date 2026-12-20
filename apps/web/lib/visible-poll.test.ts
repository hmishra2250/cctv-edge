import assert from "node:assert/strict";
import { test } from "node:test";
import { visiblePoll } from "./visible-poll.ts";

const settle = () => new Promise<void>((resolve) => setImmediate(resolve));

test("visibility polling stops network work, restores once and removes its resources", async (context) => {
  const events = new EventTarget();
  const document = Object.assign(events, { hidden: true });
  const original = Object.getOwnPropertyDescriptor(globalThis, "document");
  Object.defineProperty(globalThis, "document", { configurable: true, value: document });
  context.mock.timers.enable({ apis: ["setTimeout"] });
  let added = 0;
  let removed = 0;
  const add = events.addEventListener.bind(events);
  const remove = events.removeEventListener.bind(events);
  events.addEventListener = (...args: Parameters<typeof add>) => { added++; add(...args); };
  events.removeEventListener = (...args: Parameters<typeof remove>) => { removed++; remove(...args); };
  const requests: Array<{ signal: AbortSignal; finish: () => void }> = [];
  const stop = visiblePoll((signal) => new Promise<void>((finish) => requests.push({ signal, finish })), 15000);
  const visibility = (hidden: boolean) => {
    document.hidden = hidden;
    document.dispatchEvent(new Event("visibilitychange"));
  };
  try {
    await settle();
    context.mock.timers.tick(60000);
    assert.equal(requests.length, 0);
    visibility(false);
    await settle();
    assert.equal(requests.length, 1);
    visibility(false);
    context.mock.timers.tick(60000);
    await settle();
    assert.equal(requests.length, 1, "a slow or duplicate request cannot overlap");
    visibility(true);
    assert(requests[0].signal.aborted);
    visibility(false);
    await settle();
    assert.equal(requests.length, 2);
    requests[0].finish();
    await settle();
    context.mock.timers.tick(60000);
    await settle();
    assert.equal(requests.length, 2, "old request cannot schedule into the new visibility cycle");
    requests[1].finish();
    await settle();
    context.mock.timers.tick(15000);
    await settle();
    assert.equal(requests.length, 3);
    requests[2].finish();
    await settle();
    visibility(true);
    context.mock.timers.tick(60000);
    await settle();
    assert.equal(requests.length, 3, "hidden tab cancels the scheduled timer");
    visibility(false);
    await settle();
    stop();
    assert(requests[3].signal.aborted);
    requests[3].finish();
    visibility(true);
    visibility(false);
    context.mock.timers.tick(60000);
    await settle();
    assert.equal(requests.length, 4);
    assert.equal(added, 1);
    assert.equal(removed, 1);
  } finally {
    stop();
    if (original) Object.defineProperty(globalThis, "document", original);
    else Reflect.deleteProperty(globalThis, "document");
  }
});

test("historical data refreshes on return without scheduling recurring polls", async (context) => {
  const document = Object.assign(new EventTarget(), { hidden: false });
  const original = Object.getOwnPropertyDescriptor(globalThis, "document");
  Object.defineProperty(globalThis, "document", { configurable: true, value: document });
  context.mock.timers.enable({ apis: ["setTimeout"] });
  let calls = 0;
  const stop = visiblePoll(async () => { calls++; });
  try {
    await settle();
    context.mock.timers.tick(60000);
    await settle();
    assert.equal(calls, 1);
    document.hidden = true;
    document.dispatchEvent(new Event("visibilitychange"));
    document.hidden = false;
    document.dispatchEvent(new Event("visibilitychange"));
    await settle();
    assert.equal(calls, 2);
  } finally {
    stop();
    if (original) Object.defineProperty(globalThis, "document", original);
    else Reflect.deleteProperty(globalThis, "document");
  }
});
