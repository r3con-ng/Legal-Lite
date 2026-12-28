import assert from "node:assert/strict";
import process from "node:process";
import test from "node:test";
import { GET } from "../app/api/v1/[...path]/route.ts";

const internal = "x-legal-lite-client-ip";
const spoofed = {
  [internal]: "203.0.113.55",
  "x-forwarded-for": "203.0.113.66",
  "x-forwarded-host": "spoofed.example",
  "x-forwarded-extra": "untrusted",
  "x-real-ip": "203.0.113.77",
  forwarded: "for=203.0.113.88",
};
const cases = [
  ["local", undefined, "203.0.113.9", null],
  ["false Vercel flag", "0", "203.0.113.9", null],
  ["Vercel local development", "1", "203.0.113.9", null, "development"],
  ["Vercel production", "1", "203.0.113.9", "203.0.113.9", "production"],
  ["Vercel IPv4", "1", "203.0.113.9", "203.0.113.9"],
  ["Vercel IPv6", "1", "2001:db8::9", "2001:db8::9"],
  ["Vercel missing", "1", undefined, null],
  ["Vercel malformed", "1", "not-an-ip", null],
  ["Vercel multiple", "1", "203.0.113.9, 198.51.100.4", null],
  ["Vercel scoped IPv6", "1", "fe80::1%eth0", null],
];

for (const [name, vercel, edge, expected, environment = "preview"] of cases) {
  test(name, async (t) => {
    const previous = { VERCEL: process.env.VERCEL, VERCEL_ENV: process.env.VERCEL_ENV, BACKEND_URL: process.env.BACKEND_URL };
    t.after(() => {
      for (const [key, value] of Object.entries(previous)) {
        if (value === undefined) delete process.env[key];
        else process.env[key] = value;
      }
    });
    if (vercel === undefined) delete process.env.VERCEL;
    else process.env.VERCEL = vercel;
    process.env.VERCEL_ENV = environment;
    process.env.BACKEND_URL = "http://backend.invalid";
    const incoming = new Headers(spoofed);
    if (edge !== undefined) incoming.set("x-vercel-forwarded-for", edge);
    let upstream;
    t.mock.method(globalThis, "fetch", async (_url, init) => {
      upstream = init.headers;
      return new Response(null, { status: 204 });
    });
    const response = await GET(new Request("https://frontend.invalid/api/v1/auth/me", { headers: incoming }));
    assert.equal(response.status, 204);
    assert.equal(upstream.get(internal), expected);
    for (const key of [...Object.keys(spoofed).filter((key) => key !== internal), "x-vercel-forwarded-for"]) {
      assert.equal(upstream.has(key), false, key);
    }
  });
}
