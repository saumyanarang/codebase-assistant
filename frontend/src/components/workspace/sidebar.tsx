"use client";

import { ChevronsUpDown, LogOut, Plus } from "lucide-react";
import { useState } from "react";
import { useSWRConfig } from "swr";
import { Button, IconButton } from "@/components/ui/button";
import { Logo } from "@/components/ui/logo";
import { keys, useConversations } from "@/hooks/use-data";
import { api, type Repository } from "@/lib/api";
import { ConversationItem } from "./conversation-item";
import { RepositoryStatus, repositoryStatus } from "./repository-status";

export function Sidebar({
  login,
  repository,
  conversationId,
  canStart,
  onChooseRepository,
  onOpen,
}: {
  login: string;
  repository: Repository | undefined;
  conversationId: number | null;
  /** False while a new conversation is waiting for its first answer. */
  canStart: boolean;
  onChooseRepository: () => void;
  /** Open a conversation, or a new one for null. */
  onOpen: (conversationId: number | null) => void;
}) {
  return (
    <div className="flex h-full flex-col border-r border-line bg-panel">
      <div className="flex h-14 shrink-0 items-center px-4">
        <Logo />
      </div>

      <div className="space-y-2 px-3 pb-3">
        <button
          type="button"
          onClick={onChooseRepository}
          className="flex w-full items-center gap-2 rounded-lg border border-line-strong bg-raised px-3 py-2.5 text-left transition-colors hover:bg-hover"
        >
          <span className="min-w-0 flex-1">
            <span className="block truncate text-sm font-semibold">
              {repository?.full_name.split("/").at(-1) ?? "Choose a repository"}
            </span>
            {repository && (
              <span className="mt-1 block">
                <RepositoryStatus status={repositoryStatus(repository)} />
              </span>
            )}
          </span>
          <ChevronsUpDown className="size-4 shrink-0 text-muted" aria-hidden="true" />
          <span className="sr-only">Change repository</span>
        </button>
        <Button
          variant="secondary"
          className="w-full"
          disabled={!repository?.indexed_at || !canStart}
          onClick={() => onOpen(null)}
        >
          <Plus className="size-4" aria-hidden="true" />
          New conversation
        </Button>
      </div>

      <nav aria-label="Conversations" className="min-h-0 flex-1 overflow-y-auto px-3 pb-3">
        {repository && (
          <Conversations
            key={repository.id}
            repositoryId={repository.id}
            selectedId={conversationId}
            onOpen={onOpen}
          />
        )}
      </nav>

      <Account login={login} />
    </div>
  );
}

function Conversations({
  repositoryId,
  selectedId,
  onOpen,
}: {
  repositoryId: number;
  selectedId: number | null;
  onOpen: (conversationId: number | null) => void;
}) {
  const { data, error, mutate } = useConversations(repositoryId);
  const { mutate: mutateCache } = useSWRConfig();

  if (error && !data) {
    return (
      <p className="px-2 py-3 text-sm text-soft">
        Couldn&apos;t load your conversations.{" "}
        <button type="button" className="text-accent underline" onClick={() => void mutate()}>
          Try again
        </button>
      </p>
    );
  }
  if (!data) {
    return <p className="animate-sweep px-2 py-3 text-sm text-muted">Loading conversations…</p>;
  }
  if (data.length === 0) {
    return (
      <p className="px-2 py-3 text-sm leading-relaxed text-muted">
        Your conversations about this repository will appear here.
      </p>
    );
  }
  return (
    <>
      <h2 className="px-2 py-2 text-xs font-semibold text-muted">Conversations</h2>
      <ul className="space-y-0.5">
        {data.map((conversation) => (
          <ConversationItem
            key={conversation.id}
            conversation={conversation}
            selected={conversation.id === selectedId}
            onOpen={() => onOpen(conversation.id)}
            onDelete={async () => {
              await api.deleteConversation(repositoryId, conversation.id);
              if (conversation.id === selectedId) onOpen(null);
              // Otherwise the back button would still show it.
              const key = keys.conversation(repositoryId, conversation.id);
              await mutateCache(key, undefined, { revalidate: false });
              await mutate();
            }}
          />
        ))}
      </ul>
    </>
  );
}

function Account({ login }: { login: string }) {
  const [state, setState] = useState<"idle" | "leaving" | "failed">("idle");

  async function logOut() {
    setState("leaving");
    try {
      await api.logOut();
      window.location.replace("/");
    } catch {
      setState("failed");
    }
  }

  return (
    <div className="border-t border-line p-3">
      {state === "failed" && (
        <p role="alert" className="px-1 pb-2 text-xs text-danger">
          Couldn&apos;t sign out. Try again.
        </p>
      )}
      <div className="flex items-center gap-2.5">
        <span
          aria-hidden="true"
          className="grid size-8 shrink-0 place-items-center rounded-full bg-accent text-sm font-bold text-on-accent uppercase"
        >
          {login[0]}
        </span>
        <span className="min-w-0 flex-1 truncate text-sm">{login}</span>
        <IconButton label="Sign out" disabled={state === "leaving"} onClick={() => void logOut()}>
          <LogOut className="size-4" aria-hidden="true" />
        </IconButton>
      </div>
    </div>
  );
}
