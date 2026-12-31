type Status = "indexed" | "connected" | "available";

const labels: Record<Status, string> = {
  indexed: "Indexed",
  connected: "Connected, not indexed",
  available: "Not connected",
};

const dots: Record<Status, string> = {
  indexed: "bg-ready",
  connected: "bg-accent",
  available: "border border-muted",
};

export function repositoryStatus(
  repository: { indexed_at: string | null } | undefined,
): Status {
  if (!repository) return "available";
  return repository.indexed_at ? "indexed" : "connected";
}

export function RepositoryStatus({ status }: { status: Status }) {
  return (
    <span className="flex items-center gap-2 text-xs text-muted">
      <span className={`size-2 shrink-0 rounded-full ${dots[status]}`} aria-hidden="true" />
      {labels[status]}
    </span>
  );
}
