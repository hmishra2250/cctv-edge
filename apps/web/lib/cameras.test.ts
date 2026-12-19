import test from "node:test";
import assert from "node:assert/strict";
import { cameraForChannel, mergeCameras } from "./cameras.ts";

test("mixed camera discovery preserves generated aliases and adds missing configured channels", () => {
  const labels = [{ channel: 1, id: "shop", name: "Shop" }, { channel: 3, id: "back", name: "Back" }];
  const remote = [1, 2].map(channel => cameraForChannel(channel, labels, { host: "192.0.2.1" }));
  const merged = mergeCameras(remote, labels);
  assert.deepEqual(merged.map(camera => camera.id), ["shop", "camera_2", "back"]);
  assert.equal(merged[0].host, undefined);
  assert.equal(merged[1].host, "192.0.2.1");
});
test("configured alias wins if discovery generates the same id on another channel", () => {
  const merged = mergeCameras([cameraForChannel(2)], [{ id: "camera_2", channel: 1, name: "Front" }]);
  assert.deepEqual(merged.map(camera => camera.channel), [1]);
});
