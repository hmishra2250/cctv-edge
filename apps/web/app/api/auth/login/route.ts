import { NextResponse, type NextRequest } from "next/server";
import { timingSafeEqual } from "node:crypto";
import { createSession, sessionCookie } from "@/lib/session";
import { requestOrigin } from "@/lib/request-origin";

function same(left: string, right: string) {
  const a = Buffer.from(left); const b = Buffer.from(right);
  return a.length === b.length && timingSafeEqual(a, b);
}

export async function POST(request: NextRequest) {
  const form = await request.formData();
  const username = String(form.get("username") || "");
  const password = String(form.get("password") || "");
  const configuredUser = process.env.APP_USERNAME || "";
  const configuredPassword = process.env.APP_PASSWORD || "";
  if (!configuredUser || !configuredPassword || !same(username, configuredUser) || !same(password, configuredPassword)) {
    const login = new URL("/login", requestOrigin(request)); login.searchParams.set("error", "credentials");
    return NextResponse.redirect(login, 303);
  }
  const next = String(form.get("next") || "/");
  const destination = next.startsWith("/") && !next.startsWith("//") && !next.includes("\\") && !/[\r\n\t]/.test(next) ? next : "/";
  const response = NextResponse.redirect(new URL(destination, requestOrigin(request)), 303);
  response.cookies.set(sessionCookie.name, createSession(username), sessionCookie.options);
  return response;
}
