"use client";

import { Lock, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useSWRConfig } from "swr";
import { Button, IconButton } from "@/components/ui/button";
import { Notice } from "@/components/ui/notice";
import { keys, useAvailableRepositories } from "@/hooks/use-data";
import { api, ApiError, type Repository } from "@/lib/api";
import { RepositoryStatus, repositoryStatus } from "./repository-status";

type Row = { githubId: number; name: string; isPrivate: boolean; connected?: Repository };

/** Lists the user's repositories, to open one or connect another. */
export function RepositoryDialog({
  connected,
  selectedId,
  onSelect,
  onClose,
}: {
  connected: Repository[];
  selectedId: number | undefined;
  onSelect: (repositoryId: number) => void;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const { mutate } = useSWRConfig();
  const available = useAvailableRepositories(true);
  const [filter, setFilter] = useState("");
  const [connecting, setConnecting] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => dialog.current?.showModal(), []);

  const rows: Row[] = [
    ...connected.map((item) => ({
      githubId: item.github_id,
      name: item.full_name,
      isPrivate: item.is_private,
      connected: item,
    })),
    ...(available.data ?? [])
      .filter((item) => !connected.some((other) => other.github_id === item.github_id))
      .map((item) => ({
        githubId: item.github_id,
        name: item.full_name,
        isPrivate: item.is_private,
      })),
  ];
  const shown = rows.filter((row) => row.name.toLowerCase().includes(filter.trim().toLowerCase()));

  async function connect(githubId: number) {
    setConnecting(githubId);
    setError(null);
    try {
      const repository = await api.connect(githubId);
      await mutate(keys.repositories);
      onSelect(repository.id);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "Something went wrong.");
      setConnecting(null);
    }
  }

  return (
    <dialog
      ref={dialog}
      aria-labelledby="repositories-title"
      onClose={onClose}
      onClick={(event) => event.target === dialog.current && dialog.current.close()}
      className="m-auto w-[min(36rem,calc(100vw-2rem))] rounded-2xl border border-line-strong bg-panel text-text backdrop:bg-black/65"
    >
      <div className="flex max-h-[min(40rem,85dvh)] flex-col">
        <div className="flex items-center justify-between py-3 pr-3 pl-5">
          <h2 id="repositories-title" className="font-semibold">
            Your repositories
          </h2>
          <IconButton label="Close" onClick={() => dialog.current?.close()}>
            <X className="size-5" aria-hidden="true" />
          </IconButton>
        </div>

        {rows.length > 6 && (
          <input
            type="search"
            aria-label="Filter repositories"
            placeholder="Filter by name"
            value={filter}
            onChange={(event) => setFilter(event.target.value)}
            className="mx-5 mb-3 rounded-lg border border-line-strong bg-ground px-3 py-2 text-sm outline-none placeholder:text-muted focus:border-accent"
          />
        )}

        <div className="min-h-0 space-y-3 overflow-y-auto border-y border-line px-5 py-3">
          {error && <Notice>{error}</Notice>}
          {shown.length > 0 && (
            <ul className="divide-y divide-line">
              {shown.map((row) => (
                <li key={row.githubId} className="flex items-center gap-3 py-3">
                  <div className="min-w-0 flex-1">
                    <p className="flex items-center gap-2 text-sm">
                      <span className="truncate">{row.name}</span>
                      {row.isPrivate && (
                        <Lock className="size-3.5 shrink-0 text-muted" aria-label="Private" />
                      )}
                    </p>
                    <div className="mt-1">
                      <RepositoryStatus status={repositoryStatus(row.connected)} />
                    </div>
                  </div>
                  {row.connected ? (
                    <Button
                      variant="secondary"
                      disabled={connecting !== null}
                      onClick={() => row.connected && onSelect(row.connected.id)}
                    >
                      {row.connected.id === selectedId ? "Current" : "Open"}
                    </Button>
                  ) : (
                    <Button
                      disabled={connecting !== null}
                      onClick={() => void connect(row.githubId)}
                    >
                      {connecting === row.githubId ? "Connecting…" : "Connect"}
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          )}
          {available.isLoading && (
            <p role="status" className="animate-sweep py-2 text-sm text-soft">
              Asking GitHub for your repositories…
            </p>
          )}
          {available.error && !available.data && (
            <Notice
              action={
                <Button variant="secondary" onClick={() => void available.mutate()}>
                  Try again
                </Button>
              }
            >
              {available.error.message}
            </Notice>
          )}
          {available.data && rows.length === 0 && (
            <p className="py-2 text-sm leading-relaxed text-soft">
              No repositories yet. On GitHub, install the app you signed in with and choose
              which repositories it may read.
            </p>
          )}
          {rows.length > 0 && shown.length === 0 && (
            <p className="py-2 text-sm text-soft">No repository matches “{filter}”.</p>
          )}
        </div>

        <p className="px-5 py-4 text-sm text-muted">
          Missing one?{" "}
          <a
            href="https://github.com/settings/installations"
            target="_blank"
            rel="noopener noreferrer"
            className="text-accent underline underline-offset-3"
          >
            Choose what the app may read on GitHub
          </a>
        </p>
      </div>
    </dialog>
  );
}
