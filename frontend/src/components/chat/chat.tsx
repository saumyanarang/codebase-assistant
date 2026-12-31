"use client";

import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/notice";
import { useConversation } from "@/hooks/use-data";
import type { PendingQuestion } from "@/hooks/use-ask";
import type { Repository } from "@/lib/api";
import { Composer } from "./composer";
import { AnswerFailed, AnswerProgress, AssistantAnswer, Question } from "./messages";

const SUGGESTIONS = [
  "What does this project do, and where does it start?",
  "How are errors handled?",
  "Where are settings read, and which ones are required?",
];

/** One conversation, or an empty one waiting for its first question. */
export function Chat({
  repository,
  conversationId,
  pending,
  busy,
  onAsk,
  onDismiss,
}: {
  repository: Repository;
  conversationId: number | null;
  /** The question of this conversation that has no answer yet. */
  pending: PendingQuestion | null;
  /** Whether any question is being answered, perhaps in another conversation. */
  busy: boolean;
  onAsk: (question: string) => void;
  onDismiss: () => void;
}) {
  const [draft, setDraft] = useState("");
  const { data, error, mutate } = useConversation(repository.id, conversationId);
  const messages = data?.messages ?? [];
  const isEmpty = conversationId === null && !pending;

  // Bring the newest question to the top, so its answer can be read from there.
  const newest = useRef<HTMLDivElement>(null);
  const count = messages.length;
  useEffect(() => {
    newest.current?.scrollIntoView({ block: "start" });
  }, [count, pending]);

  const lastQuestionId = messages.findLast((message) => message.role === "user")?.id;

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto flex min-h-full max-w-3xl flex-col gap-7 px-4 py-6 sm:px-6">
          {isEmpty && (
            <div className="my-auto py-8">
              <h2 className="text-2xl font-semibold text-balance sm:text-3xl">
                What do you want to know about{" "}
                <span className="text-accent wrap-anywhere">
                  {repository.full_name.split("/").at(-1)}
                </span>
                ?
              </h2>
              <ul className="mt-6 divide-y divide-line border-y border-line">
                {SUGGESTIONS.map((suggestion) => (
                  <li key={suggestion}>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => onAsk(suggestion)}
                      className="w-full px-1 py-3.5 text-left text-soft transition-colors enabled:hover:text-accent disabled:opacity-50"
                    >
                      {suggestion}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {error && !data && (
            <Notice
              action={
                <Button variant="secondary" onClick={() => void mutate()}>
                  Try again
                </Button>
              }
            >
              {error.message}
            </Notice>
          )}
          {conversationId !== null && !data && !error && (
            <p role="status" className="animate-sweep text-sm text-soft">
              Loading the conversation…
            </p>
          )}

          {messages.map((message) => (
            <div
              key={message.id}
              ref={!pending && message.id === lastQuestionId ? newest : undefined}
              className="scroll-mt-6"
            >
              {message.role === "user" ? (
                <Question text={message.content} />
              ) : (
                <AssistantAnswer message={message} />
              )}
            </div>
          ))}

          {pending && (
            <div ref={newest} className="flex scroll-mt-6 flex-col gap-7">
              <Question text={pending.question} />
              {pending.error ? (
                <AnswerFailed
                  key={pending.attempt}
                  error={pending.error}
                  onRetry={() => onAsk(pending.question)}
                  onDismiss={() => {
                    setDraft(pending.question);
                    onDismiss();
                  }}
                />
              ) : (
                <AnswerProgress key={pending.attempt} />
              )}
            </div>
          )}
        </div>
      </div>

      <div className="mx-auto w-full max-w-3xl px-4 pb-4 sm:px-6">
        <Composer
          value={draft}
          onChange={setDraft}
          onSend={() => {
            onAsk(draft.trim());
            setDraft("");
          }}
          busy={busy}
          placeholder={conversationId === null ? "Ask about the code" : "Ask a follow-up"}
        />
        <p className="mt-2 text-center text-xs text-muted">
          Answers are written by AI. Open the sources to check them.
        </p>
      </div>
    </div>
  );
}
