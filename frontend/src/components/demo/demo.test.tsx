import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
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

test("the demo has no way to ask, connect, index or delete", () => {
  render(<Demo />);
  expect(screen.queryByRole("textbox")).toBeNull();
  expect(
    screen.queryByRole("button", { name: /^(send|connect|start|update|delete|new conversation)/i }),
  ).toBeNull();
});
