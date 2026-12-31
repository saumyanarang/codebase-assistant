import type { Metadata } from "next";
import { Suspense } from "react";
import { FullPageStatus } from "@/components/ui/full-page-status";
import { Workspace } from "@/components/workspace/workspace";

export const metadata: Metadata = { title: "Workspace · Codebase Assistant" };

export default function WorkspacePage() {
  return (
    <Suspense fallback={<FullPageStatus label="Opening your workspace" />}>
      <Workspace />
    </Suspense>
  );
}
