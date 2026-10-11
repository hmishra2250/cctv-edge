import { createHmac, timingSafeEqual } from "node:crypto";
import type { NextRequest } from "next/server";

const COOKIE = "cctv_edge_session";
const encoder = new TextEncoder();

function secret() {
  const value = process.env.APP_SESSION_SECRET;
  if (!value || value.length < 32) throw new Error("APP_SESSION_SECRET must be at least 32 characters");
  return value;
}

function sign(payload: string) {
  return createHmac("sha256", secret()).update(payload).digest("base64url");
}

export function createSession(username: string) {
  const payload = Buffer.from(JSON.stringify({ sub: username, exp: Date.now() + 12 * 60 * 60 * 1000 })).toString("base64url");
  return `${payload}.${sign(payload)}`;
}

export function isValidSession(value?: string) {
  if (!value) return false;
  const [payload, signature, ...extra] = value.split(".");
  if (!payload || !signature || extra.length) return false;
  const expected = Buffer.from(sign(payload));
  const supplied = Buffer.from(signature);
  if (expected.length !== supplied.length || !timingSafeEqual(expected, supplied)) return false;
  try {
    const parsed = JSON.parse(Buffer.from(payload, "base64url").toString("utf8")) as { exp?: unknown };
    return typeof parsed.exp === "number" && parsed.exp > Date.now();
  } catch {
    return false;
  }
}

export function authenticated(request: NextRequest) {
  return isValidSession(request.cookies.get(COOKIE)?.value);
}

export const sessionCookie = {
  name: COOKIE,
  options: {
    httpOnly: true,
    sameSite: "strict" as const,
    // NODE_ENV=production does not imply HTTPS for an edge appliance. Marking
    // this cookie Secure on a plain-HTTP LAN address makes browsers discard it
    // and sends users straight back to /login. Enable this explicitly when the
    // app is placed behind an HTTPS reverse proxy or tunnel.
    secure: process.env.APP_COOKIE_SECURE === "true",
    path: "/",
    maxAge: 12 * 60 * 60,
  },
};
