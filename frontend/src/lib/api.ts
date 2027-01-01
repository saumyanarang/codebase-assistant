/**
 * Every request the interface makes, with the types FastAPI answers with.
 * Keep these in step with backend/app/api/.
 */

export type User = { id: number; github_login: string };

/** A repository on GitHub that the user could connect. */
export type AvailableRepository = {
  github_id: number;
  full_name: string;
  is_private: boolean;
  connected: boolean;
};

/** A connected repository. `indexed_at` is null until it has been indexed. */
export type Repository = {
  id: number;
  github_id: number;
  full_name: string;
  is_private: boolean;
  default_branch: string;
  indexed_commit_sha: string | null;
  indexed_at: string | null;
};

export type IndexJob = {
  id: number;
  status: "queued" | "running" | "succeeded" | "failed";
  files_done: number;
  files_total: number;
  attempts: number;
  commit_sha: string | null;
  error: string | null;
  created_at: string;
  finished_at: string | null;
};

export type Citation = {
  number: number;
  path: string;
  symbol: string | null;
  start_line: number;
  end_line: number;
  commit_sha: string;
  url: string;
};

export type Message = {
  id: number;
  conversation_id: number;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  created_at: string;
};

export type Answer = Message & { answered: boolean };

/** An answer for a visitor, which is not saved. */
export type DemoAnswer = Pick<Message, "content" | "citations">;

/** An earlier message of a visitor's conversation. */
export type DemoTurn = Pick<Message, "role" | "content">;

export type Conversation = {
  id: number;
  title: string;
  created_at: string;
  updated_at: string;
};

export type ConversationDetails = Conversation & { messages: Message[] };

/** The longest question the backend accepts. */
export const MAX_QUESTION_LENGTH = 2000;

/** The longest question a visitor of the demo may ask. */
export const MAX_DEMO_QUESTION_LENGTH = 500;

/** Going here starts the GitHub login. It must be a page load, not a fetch. */
export const LOGIN_URL = "/api/auth/github/login";

/** The backend refused a request, or could not be reached (status 0). */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    /** Seconds to wait before trying again, if the backend said so. */
    readonly retryAfter: number | null = null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

const UNREACHABLE =
  "Can't reach the backend. Check that it is running, then try again.";

async function request<T>(path: string, method = "GET", body?: object): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      cache: "no-store",
      // Sends the login cookie, which JavaScript itself cannot read.
      credentials: "same-origin",
      headers: body && { "Content-Type": "application/json" },
      body: body && JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, UNREACHABLE);
  }
  if (!response.ok) throw await toError(response);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

async function toError(response: Response): Promise<ApiError> {
  let detail: unknown;
  try {
    detail = (await response.json()).detail;
  } catch {
    // FastAPI always answers in JSON, so this came from the proxy before it.
    return new ApiError(0, UNREACHABLE);
  }
  const wait = Number(response.headers.get("Retry-After"));
  return new ApiError(
    response.status,
    // Invalid input has a list of problems here instead of a sentence.
    typeof detail === "string" ? detail : "The backend didn't accept this request.",
    wait > 0 ? wait : null,
  );
}

export const api = {
  me: () => request<User>("/auth/me"),
  logOut: () => request<void>("/auth/logout", "POST"),

  /** Works without signing in, for the demo repository only. */
  askDemo: (question: string, history: DemoTurn[]) =>
    request<DemoAnswer>("/demo/questions", "POST", { question, history }),

  availableRepositories: () => request<AvailableRepository[]>("/github/repositories"),
  repositories: () => request<Repository[]>("/repositories"),
  connect: (githubId: number) =>
    request<Repository>("/repositories", "POST", { github_id: githubId }),

  startIndexing: (repositoryId: number) =>
    request<IndexJob>(`/repositories/${repositoryId}/index`, "POST"),
  /** The latest indexing job, or null if there has never been one. */
  indexJob: async (repositoryId: number): Promise<IndexJob | null> => {
    try {
      return await request<IndexJob>(`/repositories/${repositoryId}/index`);
    } catch (error) {
      // A missing repository is a 404 too, but with another message.
      if (error instanceof ApiError && error.message === "Not indexed yet") return null;
      throw error;
    }
  },

  /** Without a conversation, this starts a new one. */
  ask: (repositoryId: number, question: string, conversationId: number | null) =>
    request<Answer>(`/repositories/${repositoryId}/questions`, "POST", {
      question,
      ...(conversationId !== null && { conversation_id: conversationId }),
    }),
  conversations: (repositoryId: number) =>
    request<Conversation[]>(`/repositories/${repositoryId}/conversations`),
  conversation: (repositoryId: number, conversationId: number) =>
    request<ConversationDetails>(
      `/repositories/${repositoryId}/conversations/${conversationId}`,
    ),
  deleteConversation: (repositoryId: number, conversationId: number) =>
    request<void>(
      `/repositories/${repositoryId}/conversations/${conversationId}`,
      "DELETE",
    ),
};
