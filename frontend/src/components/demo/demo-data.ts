import type { ConversationDetails } from "@/lib/api";
import saved from "./conversations.json";

type SavedMessage = Omit<
  ConversationDetails["messages"][number],
  "id" | "conversation_id" | "created_at"
>;

/**
 * Answers that the real search, model and citation check produced for this
 * repository. Only the public code they cite is included.
 */
export const demo = {
  repository: saved.repository,
  commit: saved.commit,
  commitUrl: `https://github.com/${saved.repository}/tree/${saved.commit}`,
  conversations: (saved.conversations as SavedMessage[][]).map((messages, index) => ({
    id: index + 1,
    title: messages[0].content,
    messages: messages.map((message, position) => ({
      ...message,
      id: position + 1,
      conversation_id: index + 1,
      created_at: "",
    })),
  })),
};
