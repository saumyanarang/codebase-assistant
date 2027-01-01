"use client";

import { SearchX } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/notice";
import type { ApiError, Message } from "@/lib/api";
import { duration } from "@/lib/format";
import { AnswerMarkdown } from "./answer-markdown";
import { CitationList } from "./citation-list";

export function Question({ text }: { text: string }) {
  return (
    <div className="ml-auto w-fit max-w-[85%] rounded-xl bg-raised px-4 py-2.5 leading-relaxed wrap-anywhere whitespace-pre-wrap">
      {text}
    </div>
  );
}

export function AssistantAnswer({
  message,
}: {
  message: Pick<Message, "content" | "citations">;
}) {
  const [pointed, setPointed] = useState<number | null>(null);
  // Every real answer has a source, so having none means it was not answered.
  if (message.citations.length === 0) {
    return (
      <div className="flex gap-3 rounded-xl border border-dashed border-line-strong px-4 py-3.5 leading-relaxed text-soft">
        <SearchX className="mt-1 size-4 shrink-0 text-muted" aria-hidden="true" />
        <div>
          <p>{message.content}</p>
          <p className="mt-1 text-sm text-muted">
            Try naming a function, class or file, or ask something more specific.
          </p>
        </div>
      </div>
    );
  }
  return (
    <article>
      <AnswerMarkdown
        text={message.content}
        citations={message.citations}
        onPoint={setPointed}
      />
      <CitationList citations={message.citations} pointed={pointed} />
    </article>
  );
}

function useSeconds(): number {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => setSeconds((value) => value + 1), 1000);
    return () => clearInterval(timer);
  }, []);
  return seconds;
}

/** Shown while an answer is written. It arrives in one piece once it is checked. */
export function AnswerProgress() {
  const seconds = useSeconds();
  return (
    <div className="flex items-center gap-4 text-sm text-soft">
      <span className="flex flex-col gap-1" aria-hidden="true">
        {[16, 24, 12].map((width, index) => (
          <span
            key={width}
            className="h-1 animate-sweep rounded-full bg-accent"
            style={{ width, animationDelay: `${index * 0.3}s` }}
          />
        ))}
      </span>
      <span role="status">Finding the code and checking its sources</span>
      {seconds >= 3 && <span className="text-muted tabular-nums">{duration(seconds)}</span>}
    </div>
  );
}

/** A question that got no answer. Nothing was saved, so it can be sent again. */
export function AnswerFailed({
  error,
  onRetry,
  onDismiss,
}: {
  error: ApiError;
  onRetry: () => void;
  onDismiss: () => void;
}) {
  const waited = useSeconds();
  const left = Math.max(0, (error.retryAfter ?? 0) - waited);
  return (
    <Notice
      action={
        <span className="flex gap-2">
          <Button variant="secondary" onClick={onDismiss}>
            Edit
          </Button>
          <Button onClick={onRetry} disabled={left > 0}>
            {left > 0 ? `Try again in ${duration(left)}` : "Try again"}
          </Button>
        </span>
      }
    >
      <p>{error.message}</p>
    </Notice>
  );
}
