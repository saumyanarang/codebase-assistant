"""Reads Python files out of a repository archive, without unpacking it.

Reading in memory avoids whole classes of attack: nothing in the archive can
overwrite a file, follow a link or leave anything behind.
"""

import tarfile
from dataclasses import dataclass
from pathlib import Path

from app.services.source_filter import MAX_FILE_BYTES, is_relevant_path, read_source

MAX_ARCHIVE_BYTES = 100 * 1024 * 1024
MAX_UNPACKED_BYTES = 500 * 1024 * 1024
MAX_FILES = 5_000


class ArchiveError(Exception):
    """The repository cannot be indexed. The message is safe to show to users."""


@dataclass(frozen=True)
class SourceFile:
    """A text file from a repository."""

    path: str
    text: str


def read_source_files(archive: Path) -> list[SourceFile]:
    """Return the files worth indexing, sorted by path."""
    files: list[SourceFile] = []
    unpacked_bytes = 0
    try:
        with tarfile.open(archive, mode="r:gz") as tar:
            for member in tar:
                # A tiny archive can unpack to an enormous size ("zip bomb").
                # Stop at the declared size, before reading the contents.
                unpacked_bytes += member.size
                if unpacked_bytes > MAX_UNPACKED_BYTES:
                    raise ArchiveError("The repository is too large to index.")
                # GitHub puts everything in one folder named after the commit.
                path = member.name.partition("/")[2]
                # isfile() is false for links, which could point anywhere.
                if (
                    not member.isfile()
                    or member.size > MAX_FILE_BYTES
                    or not is_relevant_path(path)
                ):
                    continue
                content = tar.extractfile(member)
                text = read_source(content.read(), path) if content else None
                if text is None:
                    continue
                files.append(SourceFile(path, text))
                if len(files) > MAX_FILES:
                    raise ArchiveError(
                        f"The repository has more than {MAX_FILES} files to index."
                    )
    except (tarfile.TarError, EOFError, OSError) as error:
        raise ArchiveError("GitHub sent a damaged archive.") from error
    return sorted(files, key=lambda file: file.path)
