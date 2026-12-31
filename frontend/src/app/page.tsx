import { cookies } from "next/headers";
import { Landing } from "@/components/landing/landing";

export default async function Home({
  searchParams,
}: {
  searchParams: Promise<{ reason?: string | string[] }>;
}) {
  const signedOut = (await searchParams).reason === "signed-out";
  // Only a hint for which button to show. The backend decides who is signed in.
  const store = await cookies();
  const hasSession = store.has("session") || store.has("__Host-session");
  return <Landing signedOut={signedOut} hasSession={hasSession && !signedOut} />;
}
