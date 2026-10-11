export function requestOrigin(request: Pick<Request, "headers" | "url">) {
  const host = request.headers.get("x-forwarded-host") || request.headers.get("host");
  const protocol = request.headers.get("x-forwarded-proto") || new URL(request.url).protocol.replace(":", "");

  return host ? `${protocol}://${host}` : new URL(request.url).origin;
}
