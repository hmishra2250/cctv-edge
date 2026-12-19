import { NextResponse, type NextRequest } from "next/server";
import { edgeSessionIsValid } from "./lib/edge-session";
import { requestOrigin } from "./lib/request-origin";

const COOKIE = "cctv_edge_session";
const publicPaths = new Set([
  "/login", "/api/auth/login", "/manifest.webmanifest", "/icons/icon-192.png",
  "/icons/icon-512.png", "/icons/icon-maskable.png", "/icons/apple-touch-icon.png",
]);

export async function middleware(request: NextRequest) {
  const { pathname } = request.nextUrl;
  if (publicPaths.has(pathname)) return NextResponse.next();
  if (await edgeSessionIsValid(request.cookies.get(COOKIE)?.value)) {
    const response = NextResponse.next();
    response.headers.set("Cache-Control", "private, no-store");
    return response;
  }

  if (pathname.startsWith("/api/")) return NextResponse.json({ error: "Authentication required" }, { status: 401 });
  const login = new URL("/login", requestOrigin(request));
  login.searchParams.set("next", pathname);
  return NextResponse.redirect(login);
}

export const config = { matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"] };
