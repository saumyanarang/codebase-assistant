import Link from "next/link";
import { buttonClass } from "@/components/ui/button";

export default function NotFound() {
  return (
    <main className="grid min-h-dvh place-items-center p-6">
      <div className="text-center">
        <h1 className="text-2xl font-semibold">This page doesn&apos;t exist</h1>
        <Link href="/" className={buttonClass("primary", "mt-6")}>
          Go to the start page
        </Link>
      </div>
    </main>
  );
}
