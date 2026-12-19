"""Title text helpers: wrapping lines to fit a vertical frame, and safe file names."""

from __future__ import annotations

import re
import textwrap
import unicodedata


def wrap_title(title: str, max_chars: int = 22, max_lines: int = 3) -> list[str]:
    """Breaks a title into at most `max_lines` lines of about `max_chars` characters.

    Words are never split unless a single word is longer than a whole line.
    If the title doesn't fit, the last line ends with an ellipsis.
    """
    words = " ".join(title.split())
    if not words:
        return []
    lines = textwrap.wrap(words, width=max_chars, break_long_words=True, break_on_hyphens=False)
    if len(lines) <= max_lines:
        return lines
    kept = lines[:max_lines]
    last = kept[-1]
    if len(last) > max_chars - 1:
        last = last[: max_chars - 1].rstrip()
    kept[-1] = last.rstrip(" .,;:-") + "…"
    return kept


def title_layout(title: str) -> tuple[list[str], int]:
    """Picks line wrapping and a font size (px) so longer titles shrink a little."""
    lines = wrap_title(title, max_chars=20, max_lines=3)
    if len(lines) < 3 and not (lines and lines[-1].endswith("…")):
        return lines, 72
    return wrap_title(title, max_chars=26, max_lines=3), 58


def slugify(text: str, fallback: str = "clip") -> str:
    """Makes a file-name-safe slug: "Clix's 1v4!!" -> "clixs-1v4"."""
    normalized = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", normalized.replace("'", "")).strip("-").lower()
    return slug[:60].rstrip("-") or fallback
