import { CircleAlert } from "lucide-react";
import type { ReactNode } from "react";

/** A problem, and usually a way to solve it. */
export function Notice({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center gap-x-4 gap-y-3 rounded-lg border border-danger/30 bg-danger/8 px-4 py-3 text-sm"
    >
      <CircleAlert className="size-4 shrink-0 text-danger" aria-hidden="true" />
      <div className="min-w-0 flex-1 basis-48">{children}</div>
      {action}
    </div>
  );
}
