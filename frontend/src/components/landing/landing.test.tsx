import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { LOGIN_URL } from "@/lib/api";
import { Landing } from "./landing";

afterEach(cleanup);

const target = (name: string) => screen.getByRole("link", { name }).getAttribute("href");

test("a visitor can choose between the demo and signing in", () => {
  render(<Landing notice={undefined} hasSession={false} />);
  expect(target("Try the demo")).toBe("/demo");
  expect(target("Sign in with GitHub")).toBe(LOGIN_URL);
});

test("someone who is signed in can go straight to their workspace", () => {
  render(<Landing notice={undefined} hasSession={true} />);
  expect(target("Open your workspace")).toBe("/app");
  expect(target("Try the demo")).toBe("/demo");
});

test("someone who was sent back is told why", () => {
  render(<Landing notice="This account isn’t invited." hasSession={false} />);
  expect(screen.getByRole("status").textContent).toContain("isn’t invited");
});
