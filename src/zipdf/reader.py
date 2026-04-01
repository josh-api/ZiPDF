"""File reading with a pluggable handler registry.

Register new formats by decorating a function with ``@register(".ext")``.
The function must accept a file path (str) and return the text content (str).
"""

from __future__ import annotations

import os
from typing import Callable

# Truncate content beyond this limit to prevent memory issues during PDF render.
_MAX_CONTENT_CHARS = 500_000  # ~500 KB of text

# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

_HANDLERS: dict[str, Callable[[str], str]] = {}


def register(*extensions: str):
    """Decorator that registers a handler for one or more file extensions.

    Usage::

        @register(".xlsx")
        def _read_xlsx(path: str) -> str:
            ...
    """

    def decorator(fn: Callable[[str], str]) -> Callable[[str], str]:
        for ext in extensions:
            _HANDLERS[ext.lower()] = fn
        return fn

    return decorator


def read_file(path: str) -> str:
    """Read *path* using the best available handler.

    Resolution order:
    1. A handler registered for the file's extension.
    2. Plain-text UTF-8 read (the default fallback).

    Content is truncated beyond ``_MAX_CONTENT_CHARS`` to prevent memory
    issues during PDF rendering.
    """
    ext = os.path.splitext(path)[1].lower()
    handler = _HANDLERS.get(ext, _read_text)
    content = handler(path)
    if len(content) > _MAX_CONTENT_CHARS:
        content = (
            content[:_MAX_CONTENT_CHARS]
            + f"\n\n[... TRUNCATED — file exceeds {_MAX_CONTENT_CHARS:,} character limit ...]"
        )
    return content


# ---------------------------------------------------------------------------
# Built-in handlers
# ---------------------------------------------------------------------------


def _read_text(path: str) -> str:
    """Read a file as UTF-8 text, falling back to a metadata summary."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return fh.read()
    except (UnicodeDecodeError, ValueError):
        return _read_binary_fallback(path)


def _read_binary_fallback(path: str) -> str:
    """Return a short metadata summary for files that cannot be decoded."""
    stat = os.stat(path)
    size_kb = stat.st_size / 1024
    ext = os.path.splitext(path)[1] or "(no extension)"
    return (
        f"[Binary file — could not decode as UTF-8]\n"
        f"  Extension : {ext}\n"
        f"  Size      : {size_kb:,.1f} KB\n"
    )

