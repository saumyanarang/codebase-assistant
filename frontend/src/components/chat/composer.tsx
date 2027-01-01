"use client";

import { ArrowUp } from "lucide-react";
import type { FormEvent, KeyboardEvent } from "react";
import { MAX_QUESTION_LENGTH } from "@/lib/api";

/** The box for writing a question. Enter sends it, Shift+Enter adds a line. */
export function Composer({
  value,
  onChange,
  onSend,
  busy,
  placeholder,
  maxLength = MAX_QUESTION_LENGTH,
}: {
  value: string;
  onChange: (value: string) => void;
  onSend: () => void;
  busy: boolean;
  placeholder: string;
  maxLength?: number;
}) {
  const canSend = !busy && value.trim() !== "";
  const left = maxLength - value.length;

  function submit(event?: FormEvent) {
    event?.preventDefault();
    if (canSend) onSend();
  }

  function onKeyDown(event: KeyboardEvent) {
    // While composing (for example Japanese), Enter only confirms the word.
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    }
  }

  return (
    <form
      onSubmit={submit}
      className="rounded-xl border border-line-strong bg-panel transition-colors focus-within:border-accent"
    >
      <div className="flex items-end gap-2 p-2">
        <textarea
          aria-label="Your question"
          value={value}
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={onKeyDown}
          maxLength={maxLength}
          placeholder={placeholder}
          rows={1}
          className="field-sizing-content max-h-48 min-h-10 flex-1 resize-none bg-transparent px-2.5 py-2 leading-6 outline-none placeholder:text-muted"
        />
        <button
          type="submit"
          disabled={!canSend}
          aria-label="Send question"
          className="grid size-10 shrink-0 place-items-center rounded-lg bg-accent text-on-accent transition-colors enabled:hover:bg-accent-bright disabled:cursor-not-allowed disabled:bg-raised disabled:text-muted"
        >
          <ArrowUp className="size-5" aria-hidden="true" />
        </button>
      </div>
      {left < 200 && (
        <p className="px-4 pb-2 text-right text-xs text-muted tabular-nums">
          {left} characters left
        </p>
      )}
    </form>
  );
}
