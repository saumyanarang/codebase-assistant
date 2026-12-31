"use client";

import { Menu, X } from "lucide-react";
import { useEffect, useState } from "react";
import { SWRConfig, useSWRConfig } from "swr";
import { Chat } from "@/components/chat/chat";
import { Button, IconButton } from "@/components/ui/button";
import { FullPageStatus } from "@/components/ui/full-page-status";
import { Notice } from "@/components/ui/notice";
import { useAsk } from "@/hooks/use-ask";
import { keys, swrConfig, useIndexJob, useRepositories, useUser } from "@/hooks/use-data";
import { currentView, useView } from "@/hooks/use-view";
import { ApiError, type Repository } from "@/lib/api";
import { IndexPanel } from "./index-panel";
import { RepositoryDialog } from "./repository-dialog";
import { Sidebar } from "./sidebar";
import { Welcome } from "./welcome";

const isSignedOut = (error: unknown) => error instanceof ApiError && error.status === 401;

/** Leaves the page completely, so nothing private stays in memory. */
const leave = () => window.location.replace("/?reason=signed-out");

export function Workspace() {
  return (
    <SWRConfig
      value={{ ...swrConfig, onError: (error) => isSignedOut(error) && leave() }}
    >
      <SignedIn />
    </SWRConfig>
  );
}

function SignedIn() {
  const user = useUser();
  const repositories = useRepositories();
  const error = user.error ?? repositories.error;

  if (user.data && repositories.data) {
    return <Layout login={user.data.github_login} repositories={repositories.data} />;
  }
  if (error && !isSignedOut(error)) {
    return (
      <FullPageStatus>
        <Notice
          action={
            <Button
              variant="secondary"
              onClick={() => {
                void user.mutate();
                void repositories.mutate();
              }}
            >
              Try again
            </Button>
          }
        >
          {error.message}
        </Notice>
      </FullPageStatus>
    );
  }
  return <FullPageStatus label="Opening your workspace" />;
}

function Layout({ login, repositories }: { login: string; repositories: Repository[] }) {
  const { repositoryId, conversationId, open } = useView();
  const { mutate } = useSWRConfig();
  const [choosing, setChoosing] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);

  // Without one in the address, open one that is ready for questions if possible.
  const repository =
    repositoryId === null
      ? (repositories.find((item) => item.indexed_at) ?? repositories[0])
      : repositories.find((item) => item.id === repositoryId);

  const { pending, busy, ask, dismiss } = useAsk((askedRepository, conversation) => {
    // Unless the user has opened something else while waiting.
    const now = currentView();
    const sameRepository = now.repositoryId === null || now.repositoryId === askedRepository;
    if (sameRepository && now.conversationId === null) open(askedRepository, conversation);
  });
  const pendingHere =
    pending?.repositoryId === repository?.id && pending?.conversationId === conversationId
      ? pending
      : null;

  const indexJob = useIndexJob(repository?.id, (job) => {
    // The list still says "not indexed" when a job has just finished.
    const shown = repositories.find((item) => item.id === repository?.id);
    if (job?.status === "succeeded" && job.commit_sha !== shown?.indexed_commit_sha) {
      void mutate(keys.repositories);
    }
  });

  useEffect(() => {
    if (!menuOpen) return;
    const close = (event: KeyboardEvent) => event.key === "Escape" && setMenuOpen(false);
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [menuOpen]);

  function show(nextRepository: number, nextConversation: number | null) {
    open(nextRepository, nextConversation);
    setChoosing(false);
    setMenuOpen(false);
  }

  function chooseRepository() {
    setMenuOpen(false);
    setChoosing(true);
  }

  return (
    <div className="flex h-dvh overflow-hidden">
      {menuOpen && (
        <div
          className="fixed inset-0 z-10 bg-black/60 md:hidden"
          onClick={() => setMenuOpen(false)}
          aria-hidden="true"
        />
      )}
      <div
        id="sidebar"
        className={`fixed inset-y-0 left-0 z-20 w-[min(18.5rem,85vw)] shrink-0 transition-[translate,visibility] duration-200 md:visible md:static md:translate-x-0 ${
          menuOpen ? "visible translate-x-0" : "invisible -translate-x-full"
        }`}
      >
        <Sidebar
          login={login}
          repository={repository}
          conversationId={conversationId}
          canStart={!(pendingHere && conversationId === null)}
          onChooseRepository={chooseRepository}
          onOpen={(conversation) => repository && show(repository.id, conversation)}
        />
      </div>

      <main className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center gap-2 border-b border-line px-2 md:px-5">
          <IconButton
            label={menuOpen ? "Close menu" : "Open menu"}
            aria-expanded={menuOpen}
            aria-controls="sidebar"
            className="md:hidden"
            onClick={() => setMenuOpen(!menuOpen)}
          >
            {menuOpen ? <X className="size-5" /> : <Menu className="size-5" />}
          </IconButton>
          <h1 className="min-w-0 truncate text-sm font-semibold">
            {repository?.full_name ?? "Codebase Assistant"}
          </h1>
        </header>

        {repository ? (
          <>
            <IndexPanel repository={repository} job={indexJob} />
            {repository.indexed_at && (
              <Chat
                // Drafts belong to one conversation.
                key={`${repository.id}/${conversationId}`}
                repository={repository}
                conversationId={conversationId}
                pending={pendingHere}
                busy={busy}
                onAsk={(question) => void ask(repository.id, conversationId, question)}
                onDismiss={dismiss}
              />
            )}
          </>
        ) : (
          <Welcome missing={repositoryId !== null} onChoose={chooseRepository} />
        )}
      </main>

      {choosing && (
        <RepositoryDialog
          connected={repositories}
          selectedId={repository?.id}
          onSelect={(id) => show(id, null)}
          onClose={() => setChoosing(false)}
        />
      )}
    </div>
  );
}
