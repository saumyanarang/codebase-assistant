"""Splits files into pieces: Python by definition, documents by heading."""

import re
from collections.abc import Iterator
from dataclasses import dataclass

import tree_sitter_python
from tree_sitter import Language, Node, Parser

from app.models import ChunkKind
from app.services.source_filter import is_document

MAX_CHUNK_LINES = 120
MAX_CHUNK_CHARACTERS = 6_000

_LANGUAGE = Language(tree_sitter_python.language())
_HEADING = re.compile(r" {0,3}#{1,6}\s+(.+?)[\s#]*$")
_FENCE = re.compile(r"\s*(```|~~~)")


@dataclass(frozen=True)
class CodeChunk:
    """A piece of a file. Lines count from 1, and both ends are included."""

    kind: ChunkKind
    symbol: str | None
    start_line: int
    end_line: int
    content: str


@dataclass(frozen=True, eq=False)
class _Owner:
    """The definition that a line belongs to."""

    kind: ChunkKind
    symbol: str | None


def chunk_file(path: str, source: str) -> list[CodeChunk]:
    """Split a file in the way that suits its type."""
    if path.endswith(".py"):
        return chunk_python(source)
    if is_document(path):
        return _chunk_document(source)
    # Other languages have no parser here, so they are only cut to size.
    lines = source.split("\n")
    return list(_chunks(lines, [_Owner(ChunkKind.MODULE, None)] * len(lines)))


def _chunk_document(source: str) -> list[CodeChunk]:
    """Make every section of a Markdown document a chunk, named after its heading."""
    lines = source.split("\n")
    owners: list[_Owner] = []
    owner, fence = _Owner(ChunkKind.MODULE, None), None
    for line in lines:
        if mark := _FENCE.match(line):
            # A "#" between these marks is a comment in an example.
            if fence is None:
                fence = mark[1]
            elif fence == mark[1]:
                fence = None
        elif fence is None and (heading := _HEADING.match(line)):
            owner = _Owner(ChunkKind.MODULE, heading[1])
        owners.append(owner)
    return list(_chunks(lines, owners))


def chunk_python(source: str) -> list[CodeChunk]:
    """Split a file into chunks that never overlap and are in order.

    Every line is first given to the module. Each class then takes over its own
    lines, and each method takes over its lines from the class. Neighbouring lines
    with the same owner become one chunk. Tree-sitter copes with syntax errors, so
    a broken file still gives useful chunks.
    """
    lines = source.split("\n")
    owners = [_Owner(ChunkKind.MODULE, None)] * len(lines)
    root = Parser(_LANGUAGE).parse(source.encode()).root_node

    # A list of work instead of recursion: a hostile file can nest very deeply.
    pending: list[tuple[Node, str | None]] = [(root, None)]
    while pending:
        parent, class_name = pending.pop()
        for outer, definition in _definitions(parent):
            name_node = definition.child_by_field_name("name")
            if name_node is None or name_node.text is None:
                continue
            name = name_node.text.decode()
            symbol = f"{class_name}.{name}" if class_name else name
            is_class = definition.type == "class_definition"
            if is_class:
                kind = ChunkKind.CLASS
            else:
                kind = ChunkKind.METHOD if class_name else ChunkKind.FUNCTION
            first, last = _rows(outer)
            owners[first : last + 1] = [_Owner(kind, symbol)] * (last - first + 1)
            body = definition.child_by_field_name("body")
            if is_class and body is not None:
                pending.append((body, symbol))

    return list(_chunks(lines, owners))


def _definitions(parent: Node) -> Iterator[tuple[Node, Node]]:
    """Yield (whole node including decorators, definition) for direct children."""
    for child in parent.children:
        definition: Node | None = child
        if child.type == "decorated_definition":
            definition = child.child_by_field_name("definition")
        if definition is not None and definition.type in (
            "function_definition",
            "class_definition",
        ):
            yield child, definition


def _rows(node: Node) -> tuple[int, int]:
    """Return a node's first and last row, counted from 0."""
    first, last = node.start_point.row, node.end_point.row
    # Ending at column 0 means it stopped at the end of the previous line.
    if node.end_point.column == 0 and last > first:
        last -= 1
    return first, last


def _chunks(lines: list[str], owners: list[_Owner]) -> Iterator[CodeChunk]:
    start = 0
    while start < len(lines):
        end = start
        while end < len(lines) and owners[end] is owners[start]:
            end += 1
        owner = owners[start]
        for first, last in _split(lines, start, end):
            content = "\n".join(lines[first:last])
            yield CodeChunk(
                kind=owner.kind,
                symbol=owner.symbol,
                start_line=first + 1,
                end_line=last,
                # Only a single enormous line can still be over the limit.
                content=content[:MAX_CHUNK_CHARACTERS],
            )
        start = end


def _split(lines: list[str], start: int, end: int) -> Iterator[tuple[int, int]]:
    """Cut a range into pieces within the size limits, without blank edges."""
    while True:
        while start < end and not lines[start].strip():
            start += 1
        while end > start and not lines[end - 1].strip():
            end -= 1
        if start == end:
            return
        cut, characters = start, 0
        while cut < end and cut - start < MAX_CHUNK_LINES:
            characters += len(lines[cut]) + 1
            if characters > MAX_CHUNK_CHARACTERS and cut > start:
                break
            cut += 1
        if cut < end:
            # Prefer to cut at a blank line, if there is one in the second half.
            for row in range(cut - 1, start + (cut - start) // 2, -1):
                if not lines[row].strip():
                    cut = row
                    break
        last = cut
        while not lines[last - 1].strip():
            last -= 1
        yield start, last
        start = cut
