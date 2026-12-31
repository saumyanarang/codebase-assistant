import { cookies } from "next/headers";
import { Landing } from "@/components/landing/landing";

/** Why someone was sent back here. */
const notices: Record<string, string | undefined> = {
  "signed-out": "You’ve been signed out. Sign in again to continue.",
  "not-invited": "This GitHub account isn’t invited yet. You can still try the demo.",
};

export default async function Home({
  searchParams,
}: {
  searchParams: Promise<{ reason?: string | string[] }>;
}) {
  const { reason } = await searchParams;
  // Only a hint for which button to show. The backend decides who is signed in.
  const store = await cookies();
  const hasSession = store.has("session") || store.has("__Host-session");
  const notice = typeof reason === "string" ? notices[reason] : undefined;
  return <Landing notice={notice} hasSession={hasSession && !notice} />;
}
