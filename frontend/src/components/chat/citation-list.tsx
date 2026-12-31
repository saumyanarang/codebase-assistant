import { ArrowUpRight } from "lucide-react";
import type { Citation } from "@/lib/api";
import { safeGitHubUrl, sourceColour } from "@/lib/citations";
import { lineRange, splitPath } from "@/lib/format";

/** The sources of an answer. Each opens the cited lines on GitHub. */
export function CitationList({
  citations,
  pointed,
}: {
  citations: Citation[];
  /** The source whose mark in the text is being pointed at. */
  pointed: number | null;
}) {
  return (
    <section aria-label="Sources" className="mt-5">
      <h3 className="text-sm font-semibold text-soft">
        {citations.length === 1 ? "1 source" : `${citations.length} sources`}
      </h3>
      <ul className="mt-2.5 grid gap-2 sm:grid-cols-2">
        {citations.map((citation) => (
          <li key={citation.number} className="min-w-0">
            <CitationCard citation={citation} pointed={pointed === citation.number} />
          </li>
        ))}
      </ul>
    </section>
  );
}

function CitationCard({ citation, pointed }: { citation: Citation; pointed: boolean }) {
  const { folder, file } = splitPath(citation.path);
  const colour = sourceColour(citation.number);
  return (
    <a
      href={safeGitHubUrl(citation.url)}
      target="_blank"
      rel="noopener noreferrer"
      title={`Open ${citation.path} on GitHub`}
      className={`group flex h-full items-start gap-3 rounded-lg border p-3 transition-colors hover:bg-raised ${
        pointed ? "bg-raised" : "border-line bg-panel hover:border-line-strong"
      }`}
      style={pointed ? { borderColor: colour } : undefined}
    >
      <span
        className="grid h-5 min-w-5 shrink-0 place-items-center rounded px-1 font-mono text-xs font-semibold text-ground"
        style={{ background: colour }}
      >
        {citation.number}
      </span>
      <span className="min-w-0 flex-1">
        <span className="block font-mono text-[0.8125rem] leading-5 wrap-anywhere">
          <span className="text-muted">{folder}</span>
          <span className="font-semibold text-text">{file}</span>
        </span>
        <span className="mt-1 flex flex-wrap gap-x-3 text-xs text-soft">
          {citation.symbol && (
            <span className="font-mono wrap-anywhere" style={{ color: colour }}>
              {citation.symbol}
            </span>
          )}
          <span>{lineRange(citation.start_line, citation.end_line)}</span>
        </span>
      </span>
      <ArrowUpRight
        className="size-4 shrink-0 text-muted transition-colors group-hover:text-text"
        aria-hidden="true"
      />
    </a>
  );
}
