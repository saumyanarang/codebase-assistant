"use client";

import { startTransition, useState } from "react";
import { useSWRConfig } from "swr";
import { api, ApiError } from "@/lib/api";
import { keys } from "./use-data";

/** A question that has been sent but has no answer yet, or failed. */
export type PendingQuestion = {
  repositoryId: number;
  /** Null while it is starting a new conversation. */
  conversationId: number | null;
  question: string;
  attempt: number;
  error?: ApiError;
};

/**
 * Sends questions, one at a time: the free limits allow little more.
 * `onStarted` is called when a question has created a new conversation.
 */
export function useAsk(
  onStarted: (repositoryId: number, conversationId: number) => void,
) {
  const { mutate } = useSWRConfig();
  const [pending, setPending] = useState<PendingQuestion | null>(null);

  async function ask(
    repositoryId: number,
    conversationId: number | null,
    question: string,
  ) {
    const sent = {
      repositoryId,
      conversationId,
      question,
      attempt: (pending?.attempt ?? 0) + 1,
    };
    setPending(sent);
    let id: number;
    try {
      id = (await api.ask(repositoryId, question, conversationId)).conversation_id;
    } catch (error) {
      const reason =
        error instanceof ApiError ? error : new ApiError(0, "Something went wrong.");
      setPending({ ...sent, error: reason });
      // This ends the session here too, if that was the reason.
      if (reason.status === 401) void mutate(keys.user);
      return;
    }
    // Load the saved messages first, so the answer replaces the progress at once.
    const key = keys.conversation(repositoryId, id);
    await mutate(key, api.conversation(repositoryId, id), { revalidate: false }).catch(
      () => mutate(key),
    );
    startTransition(() => setPending(null));
    if (conversationId === null) onStarted(repositoryId, id);
    void mutate(keys.conversations(repositoryId));
  }

  return {
    pending,
    busy: pending !== null && !pending.error,
    ask,
    dismiss: () => setPending(null),
  };
}
