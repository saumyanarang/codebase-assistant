import { cleanup, render, screen } from "@testing-library/react";
import type { SWRResponse } from "swr";
import { afterEach, expect, test } from "vitest";
import type { ApiError, IndexJob, Repository } from "@/lib/api";
import { IndexPanel } from "./index-panel";

afterEach(cleanup);

const repository: Repository = {
  id: 1,
  github_id: 11,
  full_name: "octocat/hello",
  is_private: false,
  default_branch: "main",
  indexed_commit_sha: null,
  indexed_at: null,
};

function show(job: Partial<IndexJob> | null, changes: Partial<Repository> = {}) {
  const response = { data: job, isLoading: false } as SWRResponse<IndexJob | null, ApiError>;
  render(<IndexPanel repository={{ ...repository, ...changes }} job={response} />);
}

test("a repository that was never indexed can be", () => {
  show(null);
  expect(screen.getByRole("button", { name: "Start indexing" })).toBeTruthy();
});

test("progress is shown while indexing, without a way to start twice", () => {
  show({ status: "running", files_done: 3, files_total: 69 });
  expect(screen.getByText("3 of 69 files")).toBeTruthy();
  expect(screen.queryByRole("button")).toBeNull();
});

test("a waiting job says how to start the worker", () => {
  show({ status: "queued", error: null });
  expect(screen.getByText(/app\.worker --once/)).toBeTruthy();
});

test("a job waiting for another try says what went wrong", () => {
  show({ status: "queued", error: "The rate limit is reached." });
  expect(screen.getByRole("status").textContent).toContain("The rate limit is reached.");
});

test("a failure shows its reason and offers another try", () => {
  show({ status: "failed", error: "The repository is too large to index." });
  expect(screen.getByRole("alert").textContent).toContain("too large");
  expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
});

test("an indexed repository shows its commit", () => {
  show(null, { indexed_at: "2026-01-01T00:00:00Z", indexed_commit_sha: "abcdef1234" });
  expect(screen.getByText("abcdef1")).toBeTruthy();
});
