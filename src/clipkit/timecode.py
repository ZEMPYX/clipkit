"""Parsing and formatting of timestamps like 90, 1:30 or 01:02:03.5."""

from __future__ import annotations

import re

_TIMECODE = re.compile(r"^(?:(\d+):)?(?:(\d+):)?(\d+(?:\.\d+)?)$")


def parse_timestamp(value: str | float | int) -> float:
    """Converts "SS", "MM:SS" or "HH:MM:SS" (seconds may have decimals) to seconds.

    >>> parse_timestamp("1:30")
    90.0
    """
    if isinstance(value, (int, float)):
        if value < 0:
            raise ValueError(f"timestamp can't be negative: {value}")
        return float(value)

    text = value.strip()
    match = _TIMECODE.match(text)
    if not match:
        raise ValueError(f"not a timestamp: {value!r} (use SS, MM:SS or HH:MM:SS)")

    first, second, seconds = match.groups()
    if second is not None:  # HH:MM:SS
        hours, minutes = int(first), int(second)
    elif first is not None:  # MM:SS
        hours, minutes = 0, int(first)
    else:  # SS
        hours, minutes = 0, 0

    secs = float(seconds)
    if (first is not None and secs >= 60) or (second is not None and minutes >= 60):
        raise ValueError(f"not a timestamp: {value!r} (minutes and seconds must be under 60)")
    return hours * 3600 + minutes * 60 + secs


def format_timestamp(seconds: float) -> str:
    """Formats seconds as H:MM:SS.mmm, the form ffmpeg accepts.

    >>> format_timestamp(90.5)
    '0:01:30.500'
    """
    if seconds < 0:
        raise ValueError("seconds can't be negative")
    millis = round(seconds * 1000)
    hours, rem = divmod(millis, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours}:{minutes:02d}:{secs:02d}.{ms:03d}"
