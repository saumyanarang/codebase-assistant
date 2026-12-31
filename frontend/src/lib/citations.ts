import type { PhrasingContent, Root, RootContent } from "mdast";

const SOURCE_COLOURS = 6;
const LINK_PREFIX = "#source-";

/** The colour shared by a citation's marks and its card. */
export function sourceColour(number: number): string {
  return `var(--source-${((number - 1) % SOURCE_COLOURS) + 1})`;
}

/** The citation number a link made by `remarkCitations` stands for. */
export function citationNumber(href: string | undefined): number | null {
  const match = href?.match(/^#source-(\d+)$/);
  return match ? Number(match[1]) : null;
}

/** Only GitHub addresses may be opened from an answer. */
export function safeGitHubUrl(url: string | undefined): string | undefined {
  return url?.startsWith("https://github.com/") ? url : undefined;
}

/**
 * A Markdown plugin that turns the marks the backend adds, such as "[1][2]" at
 * the end of a paragraph, into links. Text like `items[1]` elsewhere is code.
 */
export function remarkCitations() {
  return (tree: Root) => visit(tree);
}

function visit(node: Root | RootContent): void {
  if (!("children" in node)) return;
  if (node.type === "paragraph" || node.type === "heading") {
    node.children = splitMarks(node.children);
    return;
  }
  for (const child of node.children) visit(child as RootContent);
}

function splitMarks(children: PhrasingContent[]): PhrasingContent[] {
  const last = children.at(-1);
  if (last?.type !== "text") return children;
  const match = last.value.match(/(?:^|\s)((?:\[\d+\])+)\s*$/);
  if (!match) return children;

  const marks: PhrasingContent[] = [...match[1].matchAll(/\d+/g)].map(([number]) => ({
    type: "link",
    url: `${LINK_PREFIX}${number}`,
    children: [{ type: "text", value: number }],
  }));
  const before = last.value.slice(0, match.index).trimEnd();
  const isAlone = !before && children.length === 1;
  return [
    ...children.slice(0, -1),
    ...(isAlone ? [] : [{ type: "text" as const, value: `${before} ` }]),
    ...marks,
  ];
}
