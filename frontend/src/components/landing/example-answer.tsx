import { sourceColour } from "@/lib/citations";

const FILE =
  "https://github.com/saumyanarang/codebase-assistant/blob/e64cb78bbb79889ef6e7eabeb204bc4b3e9dbb3c/backend/app/services/questions.py";

/** Real lines from this project, at the commit the links point to. */
const excerpts = [
  {
    number: 1,
    first: 141,
    cited: [142, 144],
    lines: [
      "source = sources[citation.source - 1]",
      "return (",
      "    source.start_line <= citation.start_line <= …",
      ")",
    ],
  },
  {
    number: 2,
    first: 118,
    cited: [119, 120],
    lines: [
      "valid = [c for c in paragraph.citations if …]",
      "if not valid or not paragraph.text.strip():",
      "    continue",
    ],
  },
];

function Mark({ number }: { number: number }) {
  return (
    <span
      className="ml-1 inline-grid h-5 min-w-5 place-items-center rounded px-1 align-[0.1em] font-mono text-xs font-semibold text-ground"
      style={{ background: sourceColour(number) }}
    >
      {number}
    </span>
  );
}

export function ExampleAnswer() {
  return (
    <figure className="min-w-0 overflow-hidden rounded-2xl border border-line-strong bg-panel">
      <figcaption className="border-b border-line px-5 py-3 text-sm text-muted">
        Example, from this project&apos;s own code
      </figcaption>
      <div className="space-y-5 p-5">
        <p className="ml-auto w-fit max-w-[90%] rounded-xl bg-raised px-4 py-2.5">
          How do you stop the AI inventing sources?
        </p>
        <div className="space-y-3 leading-relaxed text-soft">
          <p>
            Each citation must lie inside code that was really retrieved.
            <Mark number={1} />
          </p>
          <p>
            A paragraph without a valid citation is dropped.
            <Mark number={2} />
          </p>
        </div>
        <div className="space-y-3">
          {excerpts.map(({ number, first, cited, lines }) => (
            <a
              key={number}
              href={`${FILE}#L${cited[0]}-L${cited[1]}`}
              target="_blank"
              rel="noopener noreferrer"
              className="block overflow-hidden rounded-lg border border-line bg-ground transition-colors hover:border-line-strong"
            >
              <span className="flex items-center gap-2 border-b border-line px-3 py-2 font-mono text-xs text-soft">
                <span
                  className="size-2 rounded-xs"
                  style={{ background: sourceColour(number) }}
                />
                questions.py
                <span className="ml-auto text-muted">
                  Lines {cited[0]}–{cited[1]}
                </span>
              </span>
              <code className="block overflow-hidden py-2 font-mono text-xs leading-6">
                {lines.map((line, index) => {
                  const lineNumber = first + index;
                  const isCited = lineNumber >= cited[0] && lineNumber <= cited[1];
                  return (
                    <span
                      key={lineNumber}
                      className={`flex whitespace-pre ${isCited ? "text-text" : "text-muted"}`}
                      style={
                        isCited
                          ? {
                              background: `color-mix(in srgb, ${sourceColour(number)} 14%, transparent)`,
                            }
                          : undefined
                      }
                    >
                      <span className="w-12 shrink-0 pr-4 text-right text-muted">
                        {lineNumber}
                      </span>
                      {line}
                    </span>
                  );
                })}
              </code>
            </a>
          ))}
        </div>
      </div>
    </figure>
  );
}
