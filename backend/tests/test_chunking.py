"""Tests for splitting Python code into chunks."""

from pathlib import Path

import pytest

from app.models import ChunkKind
from app.services.chunking import (
    MAX_CHUNK_CHARACTERS,
    MAX_CHUNK_LINES,
    CodeChunk,
    chunk_file,
    chunk_python,
)

SOURCE = '''"""Module."""

import os

@decorator
def first(a):
    return a


class Greeter:
    """Says hello."""

    name = "x"

    @property
    def greeting(self):
        def inner():
            pass
        return inner

    class Nested:
        async def deep(self): ...

LAST = 1
'''


def summary(chunks: list[CodeChunk]) -> list[tuple[str, str | None, int, int]]:
    return [(c.kind.value, c.symbol, c.start_line, c.end_line) for c in chunks]


def check_invariants(source: str, chunks: list[CodeChunk]) -> None:
    """Every line with code is in exactly one chunk, with its true content."""
    lines = source.split("\n")
    covered: list[int] = []
    for chunk in chunks:
        assert chunk.end_line - chunk.start_line < MAX_CHUNK_LINES
        assert len(chunk.content) <= MAX_CHUNK_CHARACTERS
        content = "\n".join(lines[chunk.start_line - 1 : chunk.end_line])
        assert content[:MAX_CHUNK_CHARACTERS] == chunk.content
        covered += range(chunk.start_line, chunk.end_line + 1)
    assert covered == sorted(set(covered))
    code = {number for number, line in enumerate(lines, 1) if line.strip()}
    assert code <= set(covered)


def test_functions_classes_and_methods_become_chunks() -> None:
    chunks = chunk_python(SOURCE)

    assert summary(chunks) == [
        ("module", None, 1, 3),
        ("function", "first", 5, 7),
        ("class", "Greeter", 10, 13),
        ("method", "Greeter.greeting", 15, 19),
        ("class", "Greeter.Nested", 21, 21),
        ("method", "Greeter.Nested.deep", 22, 22),
        ("module", None, 24, 24),
    ]
    check_invariants(SOURCE, chunks)


def test_long_functions_are_split_at_blank_lines() -> None:
    body = "\n".join(
        f"    x{n} = {n}" + ("\n" if n % 10 == 9 else "") for n in range(200)
    )
    source = f"def long():\n{body}\n"

    chunks = chunk_python(source)

    assert len(chunks) > 1
    assert {c.symbol for c in chunks} == {"long"}
    assert all(c.content.strip().startswith(("def", "x")) for c in chunks)
    assert all(c.content.endswith("9") for c in chunks)
    check_invariants(source, chunks)


@pytest.mark.parametrize(
    "source",
    [
        "def broken(:\n    return\n\ndef fine():\n    return 1\n",
        "x = '" + "a" * 20_000 + "'\n",
        "def one(): pass; x = 1\ndef two(): pass",
        "class A: pass\n",
        "# only a comment",
        "text = '\x0c \u2028 é'\ndef after(): pass\n",
        "\n".join("    " * n + f"class C{n}:" for n in range(300)),
    ],
)
def test_unusual_files_are_still_covered(source: str) -> None:
    check_invariants(source, chunk_python(source))


def test_empty_source_has_no_chunks() -> None:
    assert chunk_python("") == chunk_python("\n\n") == []


def test_our_own_code_is_chunked_correctly() -> None:
    for path in (Path(__file__).parents[1] / "app").rglob("*.py"):
        source = path.read_text()
        check_invariants(source, chunk_python(source))


def test_chunk_kinds_match_the_database() -> None:
    assert {c.kind for c in chunk_python(SOURCE)} == set(ChunkKind)


def test_documents_are_split_at_headings_but_not_inside_examples() -> None:
    source = "Intro\n\n# Setup ##\n```sh\n# a comment\nrun\n```\n## Use\nAsk.\n"
    chunks = chunk_file("docs/README.md", source)
    check_invariants(source, chunks)
    assert [(c.symbol, c.start_line, c.end_line) for c in chunks] == [
        (None, 1, 1),
        ("Setup", 3, 7),
        ("Use", 8, 9),
    ]


def test_other_languages_are_only_cut_to_size() -> None:
    source = "\n".join(f"const x{n} = {n};" for n in range(300))
    chunks = chunk_file("src/app.ts", source)
    check_invariants(source, chunks)
    assert len(chunks) == 3
