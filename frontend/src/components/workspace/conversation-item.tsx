"use client";

import { Trash2 } from "lucide-react";
import { useState } from "react";
import type { Conversation } from "@/lib/api";
import { shortDate } from "@/lib/format";

export function ConversationItem({
  conversation,
  selected,
  onOpen,
  onDelete,
}: {
  conversation: Conversation;
  selected: boolean;
  onOpen: () => void;
  onDelete: () => Promise<void>;
}) {
  const [state, setState] = useState<"idle" | "confirming" | "deleting" | "failed">("idle");

  if (state !== "idle") {
    return (
      <li className="rounded-lg bg-raised px-3 py-2.5 text-sm">
        <p>{state === "failed" ? "Couldn’t delete it. Try again?" : "Delete this conversation?"}</p>
        <div className="mt-2 flex gap-4 font-semibold">
          <button
            type="button"
            className="text-danger disabled:opacity-50"
            disabled={state === "deleting"}
            onClick={() => {
              setState("deleting");
              onDelete().catch(() => setState("failed"));
            }}
          >
            {state === "deleting" ? "Deleting…" : "Delete"}
          </button>
          <button
            type="button"
            autoFocus
            className="text-soft disabled:opacity-50"
            disabled={state === "deleting"}
            onClick={() => setState("idle")}
          >
            Keep
          </button>
        </div>
      </li>
    );
  }
  return (
    <li
      className={`group flex items-center rounded-lg transition-colors hover:bg-raised ${
        selected ? "bg-raised" : ""
      }`}
    >
      <button
        type="button"
        onClick={onOpen}
        aria-current={selected ? "page" : undefined}
        className="min-w-0 flex-1 rounded-lg px-3 py-2 text-left"
      >
        <span className={`block truncate text-sm ${selected ? "text-accent" : "text-soft"}`}>
          {conversation.title}
        </span>
        <span className="block text-xs text-muted">{shortDate(conversation.updated_at)}</span>
      </button>
      <button
        type="button"
        aria-label={`Delete “${conversation.title}”`}
        title="Delete"
        onClick={() => setState("confirming")}
        className="mr-1 grid size-8 shrink-0 place-items-center rounded-md text-muted transition-opacity hover:text-danger focus-visible:opacity-100 pointer-fine:opacity-0 pointer-fine:group-hover:opacity-100"
      >
        <Trash2 className="size-4" aria-hidden="true" />
      </button>
    </li>
  );
}
