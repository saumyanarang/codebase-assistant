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
import { useDemoChat } from "@/hooks/use-demo-chat";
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
  const { questions, busy, ask, dismiss, startAgain } = useDemoChat();
  const newest = useRef<HTMLDivElement>(null);
  const last = questions.at(-1);

  // Bring the newest question to the top, so its answer can be read from there.
  useEffect(() => {
    if (selected === "live") newest.current?.scrollIntoView({ block: "start" });
    else scroller.current?.scrollTo({ top: 0 });
  }, [selected, last]);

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
      sidebar={<DemoSidebar selected={selected} chat={questions[0]?.question} onOpen={open} />}
    >
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-b border-line px-4 py-2 text-sm text-soft md:px-5">
        <p>
          {selected === "live" ? (
            <>
              <strong className="font-semibold text-accent">Live chat.</strong> Answered
              from this project’s current index. Only this page remembers it.
            </>
          ) : (
            <>
              <strong className="font-semibold text-accent">Saved answer.</strong> The app
              wrote it about its own code. Ask your own question below.
            </>
          )}
        </p>
        {selected === "live" && !busy && (
          <button
            type="button"
            onClick={() => {
              startAgain();
              open(0);
            }}
            className="font-semibold text-soft underline underline-offset-4 transition-colors hover:text-accent"
          >
            End chat
          </button>
        )}
        {selected !== "live" && (
          <a
            href={demo.commitUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 text-muted transition-colors hover:text-accent md:ml-auto"
          >
            <GitCommitHorizontal className="size-4" aria-hidden="true" />
            Code at <span className="font-mono text-xs">{demo.commit.slice(0, 7)}</span>
          </a>
        )}
      </div>

      <div ref={scroller} className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto flex max-w-3xl flex-col gap-7 px-4 py-6 sm:px-6">
          {selected === "live" ? (
            questions.map((item) => (
              <div
                key={item.id}
                ref={item === last ? newest : undefined}
                className="flex scroll-mt-6 flex-col gap-7"
              >
                <Question text={item.question} />
                {item.answer ? (
                  <AssistantAnswer message={item.answer} />
                ) : item.error ? (
                  <AnswerFailed
                    error={item.error}
                    onRetry={() => send(item.question)}
                    onDismiss={() => {
                      setDraft(item.question);
                      dismiss();
                      if (questions.length === 1) open(0);
                    }}
                  />
                ) : (
                  <AnswerProgress />
                )}
              </div>
            ))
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
          placeholder={
            last ? "Ask a follow-up in your chat" : "Ask your own question about this code"
          }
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
  chat,
  onOpen,
}: {
  selected: number | "live";
  /** The first question of the visitor's own chat, if there is one. */
  chat: string | undefined;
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
        {chat && (
          <>
            <h2 className="px-2 py-2 text-xs font-semibold text-muted">Your chat</h2>
            <SidebarItem
              title={chat}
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
