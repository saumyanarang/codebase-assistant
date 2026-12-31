"use client";

import { useSearchParams } from "next/navigation";
import { useCallback } from "react";

function toId(value: string | null): number | null {
  const id = Number(value);
  return Number.isSafeInteger(id) && id > 0 ? id : null;
}

function read(params: { get(name: string): string | null }) {
  return { repositoryId: toId(params.get("repo")), conversationId: toId(params.get("chat")) };
}

/** What the address bar says now, for use after waiting for something. */
export const currentView = () => read(new URLSearchParams(window.location.search));

/**
 * The open repository and conversation. They are kept in the address, so
 * reloading, the back button and bookmarks all work.
 */
export function useView() {
  const view = read(useSearchParams());
  const open = useCallback((repositoryId: number, conversationId: number | null) => {
    const chat = conversationId === null ? "" : `&chat=${conversationId}`;
    // Next.js follows this, without asking its server for the page again.
    window.history.pushState(null, "", `/app?repo=${repositoryId}${chat}`);
  }, []);
  return { ...view, open };
}
