"use client";

import { ArrowLeft, ArrowRight, ArrowUpRight, GitCommitHorizontal } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { AssistantAnswer, Question } from "@/components/chat/messages";
import { AppShell } from "@/components/ui/app-shell";
import { buttonClass } from "@/components/ui/button";
import { Logo } from "@/components/ui/logo";
import { RepositoryStatus } from "@/components/workspace/repository-status";
import { demo } from "./demo-data";

/**
 * Saved conversations about this project. The page makes no requests to the
 * backend, so visitors need no account and cannot use anyone's API keys.
 */
export function Demo() {
  const [selected, setSelected] = useState(0);
  const [menuOpen, setMenuOpen] = useState(false);
  const scroller = useRef<HTMLDivElement>(null);
  const conversation = demo.conversations[selected];
  const next = demo.conversations[selected + 1];

  useEffect(() => {
    scroller.current?.scrollTo({ top: 0 });
  }, [selected]);

  function open(index: number) {
    setSelected(index);
    setMenuOpen(false);
  }

  return (
    <AppShell
      title={demo.repository}
      menuOpen={menuOpen}
      onMenuChange={setMenuOpen}
      sidebar={<DemoSidebar selected={selected} onOpen={open} />}
    >
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-b border-line px-4 py-2 text-sm text-soft md:px-5">
        <p>
          <strong className="font-semibold text-accent">Read-only demo.</strong> The app
          wrote these answers about its own code. They are saved, not live.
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
                onClick={() => open(selected + 1)}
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
        </div>
      </div>
    </AppShell>
  );
}

function DemoSidebar({
  selected,
  onOpen,
}: {
  selected: number;
  onOpen: (index: number) => void;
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
        <h2 className="px-2 py-2 text-xs font-semibold text-muted">Example conversations</h2>
        <ul className="space-y-0.5">
          {demo.conversations.map((conversation, index) => (
            <li key={conversation.id}>
              <button
                type="button"
                onClick={() => onOpen(index)}
                aria-current={index === selected ? "page" : undefined}
                className={`w-full rounded-lg px-3 py-2 text-left text-sm leading-snug transition-colors hover:bg-raised ${
                  index === selected ? "bg-raised text-accent" : "text-soft"
                }`}
              >
                {conversation.title}
              </button>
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
