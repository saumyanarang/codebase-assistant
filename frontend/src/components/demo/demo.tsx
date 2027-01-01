"use client";

import { ArrowLeft, ArrowRight, ArrowUpRight, GitCommitHorizontal } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Composer } from "@/components/chat/composer";
import {
  AnswerFailed,
  AnswerProgress,
  AssistantAnswer,
  Question,
} from "@/components/chat/messages";
import { AppShell } from "@/components/ui/app-shell";
import { buttonClass } from "@/components/ui/button";
import { Logo } from "@/components/ui/logo";
import { RepositoryStatus } from "@/components/workspace/repository-status";
import { MAX_DEMO_QUESTION_LENGTH } from "@/lib/api";
import { useDemoAsk } from "@/hooks/use-demo-ask";
import { demo } from "./demo-data";

/**
 * Saved conversations about this project, and a box for asking one's own question.
 * Only sending a question contacts the backend, which limits how many it answers.
 */
export function Demo() {
  const [selected, setSelected] = useState<number | "live">(0);
  const [menuOpen, setMenuOpen] = useState(false);
  const scroller = useRef<HTMLDivElement>(null);
  const [draft, setDraft] = useState("");
  const { asked, busy, ask, dismiss } = useDemoAsk();

  useEffect(() => {
    scroller.current?.scrollTo({ top: 0 });
  }, [selected, asked?.attempt]);

  function open(view: number | "live") {
    setSelected(view);
    setMenuOpen(false);
  }

  function send(question: string) {
    void ask(question);
    open("live");
  }

  return (
    <AppShell
      title={demo.repository}
      menuOpen={menuOpen}
      onMenuChange={setMenuOpen}
      sidebar={<DemoSidebar selected={selected} asked={asked?.question} onOpen={open} />}
    >
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-b border-line px-4 py-2 text-sm text-soft md:px-5">
        <p>
          {selected === "live" ? (
            <>
              <strong className="font-semibold text-accent">Live question.</strong>{" "}
              Answered from this project’s current index, and not saved.
            </>
          ) : (
            <>
              <strong className="font-semibold text-accent">Saved answer.</strong> The app
              wrote it about its own code. Ask your own question below.
            </>
          )}
        </p>
        <a
          href={demo.commitUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1.5 text-muted transition-colors hover:text-accent md:ml-auto"
        >
          <GitCommitHorizontal className="size-4" aria-hidden="true" />
          Code at <span className="font-mono text-xs">{demo.commit.slice(0, 7)}</span>
        </a>
      </div>

      <div ref={scroller} className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto flex max-w-3xl flex-col gap-7 px-4 py-6 sm:px-6">
          {selected === "live" ? (
            asked && (
              <>
                <Question text={asked.question} />
                {asked.answer ? (
                  <AssistantAnswer key={asked.attempt} message={asked.answer} />
                ) : asked.error ? (
                  <AnswerFailed
                    key={asked.attempt}
                    error={asked.error}
                    onRetry={() => send(asked.question)}
                    onDismiss={() => {
                      setDraft(asked.question);
                      dismiss();
                      open(0);
                    }}
                  />
                ) : (
                  <AnswerProgress key={asked.attempt} />
                )}
              </>
            )
          ) : (
            <SavedConversation index={selected} onOpen={open} />
          )}
        </div>
      </div>

      <div className="mx-auto w-full max-w-3xl px-4 pb-4 sm:px-6">
        <Composer
          value={draft}
          onChange={setDraft}
          onSend={() => {
            send(draft.trim());
            setDraft("");
          }}
          busy={busy}
          placeholder="Ask your own question about this code"
          maxLength={MAX_DEMO_QUESTION_LENGTH}
        />
        <p className="mt-2 text-center text-xs text-muted">
          Your question is sent to Voyage AI and Groq, so leave out anything private. Only
          a few live answers are available each day.
        </p>
      </div>
    </AppShell>
  );
}

function SavedConversation({
  index,
  onOpen,
}: {
  index: number;
  onOpen: (index: number) => void;
}) {
  const conversation = demo.conversations[index];
  const next = demo.conversations[index + 1];
  return (
    <>
      {conversation.messages.map((message) =>
        message.role === "user" ? (
          <Question key={message.id} text={message.content} />
        ) : (
          <AssistantAnswer key={message.id} message={message} />
        ),
      )}

      <div className="mt-2 border-t border-line pt-5">
        {next ? (
          <button
            type="button"
            onClick={() => onOpen(index + 1)}
            className="group flex w-full items-center gap-4 text-left"
          >
            <span className="min-w-0 flex-1">
              <span className="block text-sm text-muted">Next question</span>
              <span className="mt-0.5 block font-semibold transition-colors group-hover:text-accent">
                {next.title}
              </span>
            </span>
            <ArrowRight className="size-5 shrink-0 text-accent" aria-hidden="true" />
          </button>
        ) : (
          <a
            href={`https://github.com/${demo.repository}`}
            target="_blank"
            rel="noopener noreferrer"
            className={buttonClass("primary")}
          >
            See how it was built on GitHub
            <ArrowUpRight className="size-4" aria-hidden="true" />
          </a>
        )}
      </div>
    </>
  );
}

function DemoSidebar({
  selected,
  asked,
  onOpen,
}: {
  selected: number | "live";
  /** The visitor's own question, if there is one. */
  asked: string | undefined;
  onOpen: (view: number | "live") => void;
}) {
  return (
    <div className="flex h-full flex-col border-r border-line bg-panel">
      <div className="flex h-14 shrink-0 items-center px-4">
        <Logo />
      </div>
      <a
        href={`https://github.com/${demo.repository}`}
        target="_blank"
        rel="noopener noreferrer"
        className="mx-3 mb-3 flex items-center gap-2 rounded-lg border border-line-strong bg-raised px-3 py-2.5 transition-colors hover:bg-hover"
      >
        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm font-semibold">
            {demo.repository.split("/").at(-1)}
          </span>
          <span className="mt-1 block">
            <RepositoryStatus status="indexed" />
          </span>
        </span>
        <ArrowUpRight className="size-4 shrink-0 text-muted" aria-hidden="true" />
        <span className="sr-only">Open on GitHub</span>
      </a>
      <nav aria-label="Example conversations" className="min-h-0 flex-1 overflow-y-auto px-3 pb-3">
        {asked && (
          <>
            <h2 className="px-2 py-2 text-xs font-semibold text-muted">Your question</h2>
            <SidebarItem
              title={asked}
              current={selected === "live"}
              onClick={() => onOpen("live")}
            />
          </>
        )}
        <h2 className="px-2 py-2 text-xs font-semibold text-muted">Example conversations</h2>
        <ul className="space-y-0.5">
          {demo.conversations.map((conversation, index) => (
            <li key={conversation.id}>
              <SidebarItem
                title={conversation.title}
                current={index === selected}
                onClick={() => onOpen(index)}
              />
            </li>
          ))}
        </ul>
      </nav>
      <div className="border-t border-line p-3">
        {/* A page load, so the start page checks again whether you are signed in. */}
        {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
        <a href="/" className={buttonClass("secondary", "w-full")}>
          <ArrowLeft className="size-4" aria-hidden="true" />
          Back to the start page
        </a>
      </div>
    </div>
  );
}

function SidebarItem({
  title,
  current,
  onClick,
}: {
  title: string;
  current: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-current={current ? "page" : undefined}
      className={`line-clamp-3 w-full rounded-lg px-3 py-2 text-left text-sm leading-snug wrap-anywhere transition-colors hover:bg-raised ${
        current ? "bg-raised text-accent" : "text-soft"
      }`}
    >
      {title}
    </button>
  );
}
