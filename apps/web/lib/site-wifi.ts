import { execFile } from "node:child_process";
import { promisify } from "node:util";

export type SiteWifi = "disabled" | "matched" | "mismatch" | "unconfirmed";

export function classifyWifi(output: string, expected: string): SiteWifi {
  const active = output.split(/\r?\n/).filter((line) => line.startsWith("*:") && line.length > 2)
    .map((line) => line.slice(2).replace(/\\([:\\])/g, "$1"));
  if (!active.length) return "unconfirmed";
  return active.includes(expected) ? "matched" : "mismatch";
}

export async function siteWifi(): Promise<SiteWifi> {
  const expected = process.env.SITE_EXPECTED_SSID;
  if (!expected || process.env.GATEWAY_READ_ONLY !== "true") return "disabled";
  try {
    const { stdout } = await promisify(execFile)("/usr/bin/nmcli",
      ["-t", "-e", "yes", "-f", "IN-USE,SSID", "device", "wifi", "list", "--rescan", "no"],
      { timeout: 2500, env: { NODE_ENV: process.env.NODE_ENV, LC_ALL: "C.UTF-8" } });
    return classifyWifi(stdout, expected);
  } catch {
    return "unconfirmed";
  }
}
