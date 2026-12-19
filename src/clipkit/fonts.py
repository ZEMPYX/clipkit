"""Finding a bold font for titles on Windows, macOS and Linux."""

from __future__ import annotations

import os
from pathlib import Path

# Bold sans-serif fonts that ship with each OS, in order of preference.
CANDIDATES = [
    # Windows
    r"C:\Windows\Fonts\arialbd.ttf",
    r"C:\Windows\Fonts\segoeuib.ttf",
    # macOS
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    # Linux
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/liberation-sans/LiberationSans-Bold.ttf",
]


class FontNotFoundError(RuntimeError):
    pass


def find_font(preferred: str | os.PathLike[str] | None = None) -> Path:
    """Returns the font to use: the one asked for, or the first bold system font found."""
    if preferred:
        path = Path(preferred).expanduser()
        if not path.is_file():
            raise FontNotFoundError(f"font file not found: {path}")
        return path
    for candidate in CANDIDATES:
        path = Path(candidate)
        if path.is_file():
            return path
    raise FontNotFoundError(
        "couldn't find a bold system font for the title. Pass one with --font path/to/font.ttf"
    )
