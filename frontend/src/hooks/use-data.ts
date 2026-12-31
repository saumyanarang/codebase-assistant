"use client";

import useSWR, { type SWRConfiguration } from "swr";
import { api, ApiError, type IndexJob } from "@/lib/api";

/** Names of cached answers, so other code can refresh them. */
export const keys = {
  user: "user",
  available: "available",
  repositories: "repositories",
  indexJob: (repositoryId: number) => ["index", repositoryId] as const,
  conversations: (repositoryId: number) => ["conversations", repositoryId] as const,
  conversation: (repositoryId: number, conversationId: number) =>
    ["conversation", repositoryId, conversationId] as const,
};

const INDEX_POLL_MS = 4000;

export const swrConfig: SWRConfiguration = {
  revalidateOnFocus: false,
  // A refused request stays refused. Only a missing connection is worth retrying.
  shouldRetryOnError: (error) => error instanceof ApiError && error.status === 0,
  errorRetryInterval: 5000,
};

export const isUnfinished = (job: IndexJob | null | undefined) =>
  job?.status === "queued" || job?.status === "running";

export const useUser = () => useSWR(keys.user, api.me);

export const useRepositories = () => useSWR(keys.repositories, api.repositories);

/** Asks GitHub, which is slow, so only while the list is open. */
export const useAvailableRepositories = (enabled: boolean) =>
  useSWR(enabled ? keys.available : null, api.availableRepositories);

/** The latest indexing job. Keeps checking while it is unfinished. */
export const useIndexJob = (
  repositoryId: number | undefined,
  onSuccess: (job: IndexJob | null) => void,
) =>
  useSWR(
    repositoryId === undefined ? null : keys.indexJob(repositoryId),
    ([, id]) => api.indexJob(id),
    { refreshInterval: (job) => (isUnfinished(job) ? INDEX_POLL_MS : 0), onSuccess },
  );

export const useConversations = (repositoryId: number | undefined) =>
  useSWR(
    repositoryId === undefined ? null : keys.conversations(repositoryId),
    ([, id]) => api.conversations(id),
  );

export const useConversation = (
  repositoryId: number | undefined,
  conversationId: number | null,
) =>
  useSWR(
    repositoryId === undefined || conversationId === null
      ? null
      : keys.conversation(repositoryId, conversationId),
    ([, repository, conversation]) => api.conversation(repository, conversation),
  );
