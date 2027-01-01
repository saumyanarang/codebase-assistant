import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { MAX_DEMO_QUESTION_LENGTH } from "@/lib/api";
import { Demo } from "./demo";
import { demo } from "./demo-data";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const answers = demo.conversations.flatMap((conversation) =>
  conversation.messages.filter((message) => message.role === "assistant"),
);

test("every source points into the public repository at one fixed commit", () => {
  const citations = answers.flatMap((answer) => answer.citations);
  expect(citations.length).toBeGreaterThan(5);
  for (const citation of citations) {
    expect(citation.commit_sha).toBe(demo.commit);
    expect(citation.url).toBe(
      `https://github.com/saumyanarang/codebase-assistant/blob/${demo.commit}/` +
        `${citation.path}#L${citation.start_line}-L${citation.end_line}`,
    );
  }
});

test("every mark in an answer has a source, and every source a mark", () => {
  for (const { content, citations } of answers) {
    const marks = [...content.matchAll(/(?:^|\s)((?:\[\d+\])+)$/gm)].flatMap(([, group]) =>
      [...group.matchAll(/\d+/g)].map(([number]) => Number(number)),
    );
    expect(new Set(marks)).toEqual(new Set(citations.map((citation) => citation.number)));
  }
});

test("visitors can read every conversation without any request to the backend", async () => {
  const fetch = vi.fn();
  vi.stubGlobal("fetch", fetch);
  render(<Demo />);
  const list = within(screen.getByRole("navigation"));

  for (const conversation of demo.conversations) {
    await userEvent.click(list.getByRole("button", { name: conversation.title }));
    const text = screen.getByRole("main").textContent;
    for (const message of conversation.messages.filter((item) => item.role === "user")) {
      expect(text).toContain(message.content);
    }
  }
  expect(fetch).not.toHaveBeenCalled();
});

function answerWith(status: number, body: object, headers: Record<string, string> = {}) {
  const fetch = vi.fn(async () => new Response(JSON.stringify(body), { status, headers }));
  vi.stubGlobal("fetch", fetch);
  return fetch as unknown as ReturnType<typeof vi.fn>;
}

async function send(question: string) {
  await userEvent.type(screen.getByRole("textbox"), `${question}{Enter}`);
}

test("a visitor can ask a question and then go back to the saved answers", async () => {
  const fetch = answerWith(200, {
    content: "It works like this. [1]",
    citations: [answers[0].citations[0]],
  });
  render(<Demo />);
  await send("How does it work?");

  await screen.findByText(/It works like this/);
  expect(screen.getByText("Live question.")).toBeTruthy();
  expect(fetch).toHaveBeenCalledOnce();
  const [path, options] = fetch.mock.calls[0];
  expect(path).toBe("/api/demo/questions");
  expect(JSON.parse(options.body)).toEqual({ question: "How does it work?" });

  const list = within(screen.getByRole("navigation"));
  await userEvent.click(list.getByRole("button", { name: demo.conversations[1].title }));
  expect(screen.getByText("Saved answer.")).toBeTruthy();
  await userEvent.click(list.getByRole("button", { name: "How does it work?" }));
  expect(screen.getByText(/It works like this/)).toBeTruthy();
});

test("when the live questions are used up, the saved answers still work", async () => {
  answerWith(
    429,
    { detail: "Visitors have used all live questions for today." },
    { "Retry-After": "7200" },
  );
  render(<Demo />);
  await send("How?");

  await screen.findByText(/used all live questions/);
  const retry = screen.getByRole("button", { name: "Try again in 2h" });
  expect((retry as HTMLButtonElement).disabled).toBe(true);
  await userEvent.click(screen.getByRole("button", { name: "Edit" }));
  expect((screen.getByRole("textbox") as HTMLTextAreaElement).value).toBe("How?");
  expect(screen.getByRole("main").textContent).toContain(demo.conversations[0].title);
});

test("visitors can ask, but not connect, index or delete", () => {
  render(<Demo />);
  const box = screen.getByRole("textbox") as HTMLTextAreaElement;
  expect(box.maxLength).toBe(MAX_DEMO_QUESTION_LENGTH);
  expect(
    screen.queryByRole("button", { name: /^(connect|start|update|delete|new conversation)/i }),
  ).toBeNull();
});
