import type { ReactNode } from "react";
import { Logo } from "./logo";

/** Fills the page before there is anything else to show. */
export function FullPageStatus({ label, children }: { label?: string; children?: ReactNode }) {
  return (
    <main className="grid min-h-dvh place-items-center p-6">
      <div className="flex w-full max-w-md flex-col items-center gap-6">
        <Logo className="text-lg" />
        {label && (
          <p role="status" className="animate-sweep text-sm text-soft">
            {label}…
          </p>
        )}
        {children}
      </div>
    </main>
  );
}
