import { afterEach, expect, test, vi } from "vitest";
import vercel from "../vercel.json";

afterEach(() => {
  vi.unstubAllEnvs();
  vi.resetModules();
});

async function load(env: Record<string, string>) {
  for (const [name, value] of Object.entries(env)) vi.stubEnv(name, value);
  return (await import("../next.config")).default;
}

test("API calls and GitHub's callback are passed on to the backend", async () => {
  const config = await load({ BACKEND_URL: "https://api.example/", VERCEL: "1" });
  expect(await config.rewrites?.()).toEqual([
    { source: "/api/:path*", destination: "https://api.example/:path*" },
    {
      source: "/auth/github/callback",
      destination: "https://api.example/auth/github/callback",
    },
  ]);
});

test("local development needs no settings", async () => {
  const config = await load({ BACKEND_URL: "", VERCEL: "" });
  expect(JSON.stringify(await config.rewrites?.())).toContain("http://localhost:8000/");
});

test("a deployment without a backend address fails while building", async () => {
  await expect(load({ BACKEND_URL: "", VERCEL: "1" })).rejects.toThrow("BACKEND_URL");
});

test("Vercel may not cache what it passes on", async () => {
  const config = await load({});
  const uncached = vercel.headers.map((rule) => rule.source);
  expect(uncached).toEqual(["/api/:path*", "/auth/:path*"]);
  for (const { headers } of vercel.headers) {
    expect(headers).toEqual([{ key: "x-vercel-enable-rewrite-caching", value: "0" }]);
  }
  // Everything that is passed on must be covered by one of them.
  const rewrites = (await config.rewrites?.()) as { source: string }[];
  for (const { source } of rewrites) expect(source).toMatch(/^\/(api|auth)\//);
});
