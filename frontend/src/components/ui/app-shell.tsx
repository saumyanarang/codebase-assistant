"use client";

import { Menu, X } from "lucide-react";
import { type ReactNode, useEffect } from "react";
import { IconButton } from "./button";

/** The page frame: a sidebar, which is a drawer on small screens, and the content. */
export function AppShell({
  sidebar,
  title,
  menuOpen,
  onMenuChange,
  children,
}: {
  sidebar: ReactNode;
  title: string;
  menuOpen: boolean;
  onMenuChange: (open: boolean) => void;
  children: ReactNode;
}) {
  useEffect(() => {
    if (!menuOpen) return;
    const close = (event: KeyboardEvent) => event.key === "Escape" && onMenuChange(false);
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [menuOpen, onMenuChange]);

  return (
    <div className="flex h-dvh overflow-hidden">
      {menuOpen && (
        <div
          className="fixed inset-0 z-10 bg-black/60 md:hidden"
          onClick={() => onMenuChange(false)}
          aria-hidden="true"
        />
      )}
      <div
        id="sidebar"
        className={`fixed inset-y-0 left-0 z-20 w-[min(18.5rem,85vw)] shrink-0 transition-[translate,visibility] duration-200 md:visible md:static md:translate-x-0 ${
          menuOpen ? "visible translate-x-0" : "invisible -translate-x-full"
        }`}
      >
        {sidebar}
      </div>

      <main className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center gap-2 border-b border-line px-2 md:px-5">
          <IconButton
            label={menuOpen ? "Close menu" : "Open menu"}
            aria-expanded={menuOpen}
            aria-controls="sidebar"
            className="md:hidden"
            onClick={() => onMenuChange(!menuOpen)}
          >
            {menuOpen ? <X className="size-5" /> : <Menu className="size-5" />}
          </IconButton>
          <h1 className="min-w-0 truncate text-sm font-semibold">{title}</h1>
        </header>
        {children}
      </main>
    </div>
  );
}
