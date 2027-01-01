"use client";

import { useRef, useState } from "react";
import { api, ApiError, type DemoAnswer, type DemoTurn } from "@/lib/api";

/** A visitor's question. It has an answer, an error, or neither while waiting. */
export type DemoQuestion = {
  id: number;
  question: string;
  answer?: DemoAnswer;
  error?: ApiError;
};

/** How many earlier questions, with their answers, the backend accepts. */
const REMEMBERED = 2;

/**
 * A visitor's conversation. Only this page remembers it, so every question is sent
 * together with the ones before it.
 */
export function useDemoChat() {
  const [questions, setQuestions] = useState<DemoQuestion[]>([]);
  const lastId = useRef(0);

  async function ask(question: string) {
    const sent: DemoQuestion = { id: ++lastId.current, question };
    // A question that failed is replaced, whether by itself or by another one.
    const answered = questions.filter((item) => item.answer);
    setQuestions([...answered, sent]);

    // If a new conversation was started meanwhile, there is nothing to update.
    const finish = (result: Partial<DemoQuestion>) =>
      setQuestions((now) =>
        now.map((item) => (item.id === sent.id ? { ...item, ...result } : item)),
      );
    try {
      finish({ answer: await api.askDemo(question, history(answered)) });
    } catch (error) {
      finish({
        error:
          error instanceof ApiError ? error : new ApiError(0, "Something went wrong."),
      });
    }
  }

  const last = questions.at(-1);
  return {
    questions,
    busy: last !== undefined && !last.answer && !last.error,
    ask,
    /** Removes the question that failed. */
    dismiss: () => setQuestions(questions.filter((item) => !item.error)),
    startAgain: () => setQuestions([]),
  };
}

function history(answered: DemoQuestion[]): DemoTurn[] {
  return answered.slice(-REMEMBERED).flatMap(({ question, answer }) => [
    { role: "user" as const, content: question },
    { role: "assistant" as const, content: answer?.content ?? "" },
  ]);
}
