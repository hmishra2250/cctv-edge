import assert from "node:assert/strict";
import test from "node:test";
import { liveStreamPath } from "./live-stream-url.ts";

test("keeps camera playback on the authenticated app origin", () => {
  const path = liveStreamPath("camera_8", "camera_8_high", 42);

  assert.equal(path, "/api/streams/camera_8/api/stream.mp4?src=camera_8_high&mp4=all&rev=42");
  assert.equal(path.startsWith("/"), true);
  assert.equal(path.includes("127.0.0.1"), false);
});

test("encodes camera and stream identifiers", () => {
  assert.equal(
    liveStreamPath("camera/one", "camera one/high"),
    "/api/streams/camera%2Fone/api/stream.mp4?src=camera+one%2Fhigh&mp4=all&rev=0",
  );
});
