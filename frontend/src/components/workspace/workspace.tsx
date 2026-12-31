"use client";

import { useState } from "react";
import { SWRConfig, useSWRConfig } from "swr";
import { Chat } from "@/components/chat/chat";
import { AppShell } from "@/components/ui/app-shell";
import { Button } from "@/components/ui/button";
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
    <AppShell
      title={repository?.full_name ?? "Codebase Assistant"}
      menuOpen={menuOpen}
      onMenuChange={setMenuOpen}
      sidebar={
        <Sidebar
          login={login}
          repository={repository}
          conversationId={conversationId}
          canStart={!(pendingHere && conversationId === null)}
          onChooseRepository={chooseRepository}
          onOpen={(conversation) => repository && show(repository.id, conversation)}
        />
      }
    >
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

      {choosing && (
        <RepositoryDialog
          connected={repositories}
          selectedId={repository?.id}
          onSelect={(id) => show(id, null)}
          onClose={() => setChoosing(false)}
        />
      )}
    </AppShell>
  );
}
