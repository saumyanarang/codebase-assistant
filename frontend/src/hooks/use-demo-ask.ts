"use client";

import { useState } from "react";
import { api, ApiError, type DemoAnswer } from "@/lib/api";

/** A visitor's question. It has an answer, an error, or neither while waiting. */
export type DemoQuestion = {
  question: string;
  attempt: number;
  answer?: DemoAnswer;
  error?: ApiError;
};

/** Sends a visitor's questions, one at a time. Each replaces the one before. */
export function useDemoAsk() {
  const [asked, setAsked] = useState<DemoQuestion | null>(null);

  async function ask(question: string) {
    const sent = { question, attempt: (asked?.attempt ?? 0) + 1 };
    setAsked(sent);
    try {
      const answer = await api.askDemo(question);
      setAsked({ ...sent, answer });
    } catch (error) {
      const reason =
        error instanceof ApiError ? error : new ApiError(0, "Something went wrong.");
      setAsked({ ...sent, error: reason });
    }
  }

  return {
    asked,
    busy: asked !== null && !asked.answer && !asked.error,
    ask,
    dismiss: () => setAsked(null),
  };
}
