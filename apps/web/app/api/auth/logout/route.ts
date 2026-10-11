import { NextResponse } from "next/server";
import { sessionCookie } from "@/lib/session";
import { requestOrigin } from "@/lib/request-origin";

export async function POST(request: Request) {
  const response = NextResponse.redirect(new URL("/login", requestOrigin(request)), 303);
  response.cookies.set(sessionCookie.name, "", { ...sessionCookie.options, maxAge: 0 });
  return response;
}
