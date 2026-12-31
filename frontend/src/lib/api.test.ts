import { afterEach, expect, test, vi } from "vitest";
import { api, ApiError } from "./api";

function answerWith(status: number, body: unknown, headers: Record<string, string> = {}) {
  const text = typeof body === "string" ? body : JSON.stringify(body);
  const fetch = vi.fn(async () => new Response(status === 204 ? null : text, { status, headers }));
  vi.stubGlobal("fetch", fetch);
  return fetch as unknown as ReturnType<typeof vi.fn>;
}

afterEach(() => vi.unstubAllGlobals());

const failure = (promise: Promise<unknown>) =>
  promise.then(
    () => expect.fail("should have failed"),
    (error: ApiError) => error,
  );

test("a new conversation is asked for by leaving the id out", async () => {
  const fetch = answerWith(200, {});
  await api.ask(1, "How?", null);
  await api.ask(1, "And then?", 7);

  const bodies = fetch.mock.calls.map(([, init]) => JSON.parse(init.body));
  expect(bodies).toEqual([
    { question: "How?" },
    { question: "And then?", conversation_id: 7 },
  ]);
  expect(fetch.mock.calls[0][0]).toBe("/api/repositories/1/questions");
});

test("errors carry the backend's message and how long to wait", async () => {
  answerWith(429, { detail: "Limit reached" }, { "Retry-After": "8" });
  expect(await failure(api.repositories())).toMatchObject({
    status: 429,
    message: "Limit reached",
    retryAfter: 8,
  });
});

test("invalid input does not show FastAPI's raw list of problems", async () => {
  answerWith(422, { detail: [{ loc: ["body"], msg: "x" }] });
  expect((await failure(api.repositories())).message).toMatch(/didn't accept/);
});

test("an unreachable backend is recognised, directly or through the proxy", async () => {
  answerWith(500, "Internal Server Error");
  expect((await failure(api.me())).status).toBe(0);
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
  expect((await failure(api.me())).status).toBe(0);
});

test("never having been indexed is not an error, but a missing repository is", async () => {
  answerWith(404, { detail: "Not indexed yet" });
  expect(await api.indexJob(1)).toBeNull();
  answerWith(404, { detail: "Repository not found" });
  expect((await failure(api.indexJob(1))).status).toBe(404);
});

test("deleting copes with an empty answer", async () => {
  answerWith(204, "");
  await expect(api.deleteConversation(1, 2)).resolves.toBeUndefined();
});
