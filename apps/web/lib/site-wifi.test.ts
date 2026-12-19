import assert from "node:assert/strict";
import test from "node:test";
import { classifyWifi, siteWifi } from "./site-wifi.ts";

test("the camera network must be active, not just listed", () => {
  assert.equal(classifyWifi("*:Other\n:Camera\n", "Camera"), "mismatch");
  assert.equal(classifyWifi(":Other\n*:Camera\n", "Camera"), "matched");
  assert.equal(classifyWifi("*:Camera2\n", "Camera"), "mismatch");
  assert.equal(classifyWifi("*:Cam\\:A\\\\B\n", "Cam:A\\B"), "matched");
  assert.equal(classifyWifi(":Camera\n", "Camera"), "unconfirmed");
  assert.equal(classifyWifi("*:\n", "Camera"), "unconfirmed");
});

test("default installs do not depend on NetworkManager", async () => {
  delete process.env.SITE_EXPECTED_SSID;
  assert.equal(await siteWifi(), "disabled");
  process.env.SITE_EXPECTED_SSID = "Example";
  process.env.GATEWAY_READ_ONLY = "false";
  assert.equal(await siteWifi(), "disabled");
});
