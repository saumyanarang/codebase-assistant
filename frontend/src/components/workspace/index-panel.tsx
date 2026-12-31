"use client";

import { RefreshCw } from "lucide-react";
import { useState } from "react";
import type { SWRResponse } from "swr";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/notice";
import { isUnfinished } from "@/hooks/use-data";
import { api, ApiError, type IndexJob, type Repository } from "@/lib/api";
import { shortDate } from "@/lib/format";

/**
 * Starts indexing and shows how far it is. Fills the page until the repository
 * has been indexed once. Afterwards it is a thin bar, because the old index can
 * still answer questions while a new one is made.
 */
export function IndexPanel({
  repository,
  job,
}: {
  repository: Repository;
  job: SWRResponse<IndexJob | null, ApiError>;
}) {
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const current = job.data;
  const running = isUnfinished(current);

  async function start() {
    setStarting(true);
    setError(null);
    try {
      await job.mutate(api.startIndexing(repository.id), { revalidate: false });
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.message : "Something went wrong.");
    } finally {
      setStarting(false);
    }
  }

  const problem =
    error ?? (current?.status === "failed" ? (current.error ?? "Indexing failed.") : null);

  if (repository.indexed_at) {
    return (
      <div className="border-b border-line px-4 py-2 text-sm md:px-5">
        {running && current ? (
          <Progress job={current} />
        ) : (
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-muted">
            <span>
              Indexed {shortDate(repository.indexed_at)}
              {repository.indexed_commit_sha && (
                <>
                  {" at "}
                  <span className="font-mono text-xs text-soft">
                    {repository.indexed_commit_sha.slice(0, 7)}
                  </span>
                </>
              )}
            </span>
            {problem && (
              <span role="alert" className="text-danger">
                Last update failed: {problem}
              </span>
            )}
            <button
              type="button"
              disabled={starting}
              onClick={() => void start()}
              className="ml-auto inline-flex items-center gap-1.5 text-soft transition-colors hover:text-accent disabled:opacity-50"
            >
              <RefreshCw className="size-3.5" aria-hidden="true" />
              {starting ? "Starting…" : "Update index"}
            </button>
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="m-auto w-full max-w-lg p-6">
      <h2 className="text-2xl font-semibold text-balance">
        {running ? "Indexing your code" : "Index this repository to ask about it"}
      </h2>
      <p className="mt-3 leading-relaxed text-soft">
        {running
          ? "You can leave this page. Indexing continues in the background."
          : "Its Python files are split into functions and classes, then sent to Voyage AI to make them searchable. On the free plan this takes several minutes."}
      </p>
      <div className="mt-6 space-y-4">
        {job.error && !current && <Notice>{job.error.message}</Notice>}
        {problem && <Notice>{problem}</Notice>}
        {running && current ? (
          <Progress job={current} />
        ) : (
          <Button disabled={starting || job.isLoading} onClick={() => void start()}>
            {starting ? "Starting…" : problem ? "Try again" : "Start indexing"}
          </Button>
        )}
      </div>
    </div>
  );
}

function Progress({ job }: { job: IndexJob }) {
  if (job.status === "queued") {
    return (
      <div className="space-y-2 text-sm">
        <p role="status" className="text-busy">
          {job.error ? `${job.error} It will be tried again.` : "Waiting for the worker to start."}
        </p>
        <p className="text-muted">
          Nothing happening? Start the worker from the backend folder:{" "}
          <code className="font-mono text-xs text-soft wrap-anywhere">
            uv run python -m app.worker --once
          </code>
        </p>
      </div>
    );
  }
  const known = job.files_total > 0;
  return (
    <div className="flex items-center gap-4 py-0.5 text-sm">
      <progress
        aria-label="Files indexed"
        value={known ? job.files_done : undefined}
        max={known ? job.files_total : undefined}
        className="h-1.5 min-w-0 flex-1 appearance-none overflow-hidden rounded-full bg-raised [&::-moz-progress-bar]:bg-busy [&::-webkit-progress-bar]:bg-raised [&::-webkit-progress-value]:rounded-full [&::-webkit-progress-value]:bg-busy"
      />
      <span role="status" className="text-soft tabular-nums">
        {known ? `${job.files_done} of ${job.files_total} files` : "Downloading the code"}
      </span>
    </div>
  );
}
