import bash from "highlight.js/lib/languages/bash";
import json from "highlight.js/lib/languages/json";
import python from "highlight.js/lib/languages/python";
import Markdown, { type Components } from "react-markdown";
import rehypeHighlight from "rehype-highlight";
import remarkGfm from "remark-gfm";
import type { Citation } from "@/lib/api";
import {
  citationNumber,
  remarkCitations,
  safeGitHubUrl,
  sourceColour,
} from "@/lib/citations";
import { lineRange } from "@/lib/format";

const remarkPlugins = [remarkGfm, remarkCitations];
const rehypePlugins: React.ComponentProps<typeof Markdown>["rehypePlugins"] = [
  [rehypeHighlight, { languages: { python, bash, json } }],
];

/**
 * An answer's text. It was written by an AI that read untrusted code, so it may
 * not load images (which could leak data) or link anywhere except GitHub.
 */
export function AnswerMarkdown({
  text,
  citations,
  onPoint,
}: {
  text: string;
  citations: Citation[];
  /** Called with a source's number while the pointer or focus is on its mark. */
  onPoint: (number: number | null) => void;
}) {
  const components: Components = {
    img: ({ alt }) => <>{alt}</>,
    a: ({ href, children }) => {
      const number = citationNumber(href);
      const citation = citations.find((item) => item.number === number);
      if (citation) {
        return <CitationMark citation={citation} onPoint={onPoint} />;
      }
      const url = safeGitHubUrl(href);
      if (!url) return <>{children}</>;
      return (
        <a
          href={url}
          target="_blank"
          rel="noopener noreferrer"
          className="text-accent underline underline-offset-3"
        >
          {children}
        </a>
      );
    },
  };
  return (
    <div className="prose-answer">
      <Markdown
        remarkPlugins={remarkPlugins}
        rehypePlugins={rehypePlugins}
        components={components}
      >
        {text}
      </Markdown>
    </div>
  );
}

function CitationMark({
  citation,
  onPoint,
}: {
  citation: Citation;
  onPoint: (number: number | null) => void;
}) {
  const place = `${citation.path}, ${lineRange(citation.start_line, citation.end_line).toLowerCase()}`;
  return (
    <a
      href={safeGitHubUrl(citation.url)}
      target="_blank"
      rel="noopener noreferrer"
      title={place}
      aria-label={`Source ${citation.number}: ${place}`}
      onMouseEnter={() => onPoint(citation.number)}
      onMouseLeave={() => onPoint(null)}
      onFocus={() => onPoint(citation.number)}
      onBlur={() => onPoint(null)}
      className="mr-1 inline-grid h-5 min-w-5 place-items-center rounded px-1 align-[0.1em] font-mono text-xs leading-none font-semibold text-ground transition-[filter] hover:brightness-115"
      style={{ background: sourceColour(citation.number) }}
    >
      {citation.number}
    </a>
  );
}
