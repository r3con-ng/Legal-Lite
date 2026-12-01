const HOP_BY_HOP_HEADERS = [
  "connection",
  "keep-alive",
  "proxy-authenticate",
  "proxy-authorization",
  "proxy-connection",
  "te",
  "trailer",
  "transfer-encoding",
  "upgrade",
];

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const maxDuration = 300;

function proxyHeaders(source: Headers): Headers {
  const headers = new Headers(source);
  for (const value of (headers.get("connection") ?? "").split(",")) {
    const name = value.trim();
    if (name) headers.delete(name);
  }
  for (const name of HOP_BY_HOP_HEADERS) headers.delete(name);
  return headers;
}

function unavailable(message: string): Response {
  return Response.json(
    { error: { code: "BACKEND_UNAVAILABLE", message, details: [] } },
    { status: 503, headers: { "Cache-Control": "no-store" } },
  );
}

async function forward(request: Request): Promise<Response> {
  const backend = process.env.BACKEND_URL?.trim() || (process.env.VERCEL ? "" : "http://127.0.0.1:8000");
  if (!backend) return unavailable("The API service is not configured.");

  try {
    const incoming = new URL(request.url);
    const target = new URL(backend);
    target.pathname = `${target.pathname.replace(/\/+$/, "")}${incoming.pathname}`;
    target.search = incoming.search;
    const headers = proxyHeaders(request.headers);
    for (const name of ["host", "content-length", "forwarded", "x-forwarded-for", "x-forwarded-host", "x-forwarded-proto"]) {
      headers.delete(name);
    }
    headers.set("accept-encoding", "identity");
    const init: RequestInit & { duplex?: "half" } = {
      method: request.method,
      headers,
      cache: "no-store",
      redirect: "manual",
      signal: request.signal,
    };
    if (request.body) {
      init.body = request.body;
      init.duplex = "half";
    }
    const upstream = await fetch(target, init);
    const responseHeaders = proxyHeaders(upstream.headers);
    if (responseHeaders.has("content-encoding")) {
      // Fetch has already decoded the upstream body.
      responseHeaders.delete("content-encoding");
      responseHeaders.delete("content-length");
    }
    responseHeaders.set("cache-control", "no-store");
    return new Response(upstream.body, { status: upstream.status, headers: responseHeaders });
  } catch {
    return unavailable("The API service could not be reached.");
  }
}

export const GET = forward;
export const HEAD = forward;
export const POST = forward;
export const PUT = forward;
export const PATCH = forward;
export const DELETE = forward;
export const OPTIONS = forward;
