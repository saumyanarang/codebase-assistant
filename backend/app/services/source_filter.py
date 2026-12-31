"""Decides which files are indexed, and removes secrets from them.

Repository contents are untrusted. They are only ever read as text: nothing here
imports, runs or writes them to disk.
"""

import re
from pathlib import PurePosixPath

MAX_FILE_BYTES = 512 * 1024

SKIPPED_DIRECTORIES = {
    "__pycache__",
    "build",
    "dist",
    "env",
    "node_modules",
    "site-packages",
    "third_party",
    "vendor",
    "venv",
}
GENERATED_SUFFIXES = ("_pb2.py", "_pb2_grpc.py")
GENERATED_MARKER = re.compile(
    r"@generated|(auto-?|automatically )?generated.*do not edit"
    r"|do not edit.*generated",
    re.IGNORECASE,
)
REDACTED = "[REDACTED]"

# Formats that are certainly credentials, wherever they appear.
_KNOWN_SECRETS = re.compile(
    r"""
    \b(?:
        (?:AKIA|ASIA)[0-9A-Z]{16}                # AWS
      | gh[oprsu]_[A-Za-z0-9]{20,}               # GitHub
      | github_pat_[A-Za-z0-9_]{20,}
      | sk-[A-Za-z0-9_-]{20,}                    # Anthropic, OpenAI and others
      | sk_live_[A-Za-z0-9]{16,}                 # Stripe
      | xox[abprs]-[A-Za-z0-9-]{10,}             # Slack
      | AIza[A-Za-z0-9_-]{35}                    # Google
    )
    """,
    re.VERBOSE,
)
_PRIVATE_KEY = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)",
    re.DOTALL,
)
# The password in scheme://user:password@host.
_URL_PASSWORD = re.compile(r"(://[^\s:/@'\"]+:)([^\s@/'\"{}]+)(?=@)")
# password = "...", "api_key": "..." and similar. The value must look random (both
# letters and digits), which leaves ordinary words alone.
_ASSIGNED_SECRET = re.compile(
    r"""
    ((?:password|passwd|secret|token|api_?key|access_?key|private_?key)
     ["']?\s*(?::\s*\w+\s*)?[=:]\s*[rbf]?["'])
    (?=[^"'\n]*[0-9])(?=[^"'\n]*[A-Za-z])
    ([^"'\s{}]{8,})
    (?=["'])
    """,
    re.VERBOSE | re.IGNORECASE,
)


def is_relevant_path(path: str) -> bool:
    """Return whether a path is Python code written for this project."""
    parts = PurePosixPath(path).parts
    if not path.endswith(".py") or path.endswith(GENERATED_SUFFIXES):
        return False
    return not any(
        part.lower() in SKIPPED_DIRECTORIES or part.startswith(".")
        for part in parts[:-1]
    )


def read_source(data: bytes) -> str | None:
    """Return a file's text, or None if it is not suitable for indexing."""
    if len(data) > MAX_FILE_BYTES or b"\0" in data:
        return None
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None
    # One kind of line ending, so that line numbers match GitHub's.
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    header = "\n".join(text.split("\n", 10)[:10])
    if not text.strip() or GENERATED_MARKER.search(header):
        return None
    return redact_secrets(text)


def redact_secrets(text: str) -> str:
    """Replace credentials, keeping every line so that citations stay correct.

    This catches common formats, not every possible secret.
    """

    def redact_key(match: re.Match[str]) -> str:
        return REDACTED + "\n" * match.group().count("\n")

    text = _PRIVATE_KEY.sub(redact_key, text)
    text = _KNOWN_SECRETS.sub(REDACTED, text)
    text = _URL_PASSWORD.sub(rf"\1{REDACTED}", text)
    return _ASSIGNED_SECRET.sub(rf"\1{REDACTED}", text)
