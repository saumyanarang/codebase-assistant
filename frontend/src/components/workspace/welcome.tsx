import { FolderGit2 } from "lucide-react";
import { Button } from "@/components/ui/button";

/** Shown when no repository is open. */
export function Welcome({ missing, onChoose }: { missing: boolean; onChoose: () => void }) {
  return (
    <div className="m-auto max-w-md p-6 text-center">
      <h2 className="text-2xl font-semibold text-balance">
        {missing ? "This repository isn’t available" : "Choose your first repository"}
      </h2>
      <p className="mt-3 leading-relaxed text-soft">
        {missing
          ? "It may have been disconnected, or your GitHub access may have changed."
          : "Connect a Python repository from GitHub to start asking questions about it."}
      </p>
      <Button className="mt-6" onClick={onChoose}>
        <FolderGit2 className="size-4" aria-hidden="true" />
        Choose a repository
      </Button>
    </div>
  );
}
