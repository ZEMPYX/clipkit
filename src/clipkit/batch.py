"""Reads a CSV list of clips to cut from one or more source videos."""

from __future__ import annotations

import csv
from pathlib import Path

from clipkit.render import ClipKitError, Job, Layout
from clipkit.text import slugify
from clipkit.timecode import parse_timestamp

REQUIRED = {"input", "start", "end"}


def read_jobs(
    csv_path: Path,
    *,
    out_dir: Path,
    watermark: str = "",
    layout: Layout = "blur",
    font: Path | None = None,
) -> list[Job]:
    """Turns each CSV row into a Job.

    Columns: input, start, end, and optionally title and output.
    Relative paths are resolved against the CSV file's folder, so the CSV can
    sit next to the VODs it refers to.
    """
    base = csv_path.parent
    with csv_path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        headers = {h.strip().lower() for h in reader.fieldnames or []}
        missing = REQUIRED - headers
        if missing:
            raise ClipKitError(f"{csv_path.name} is missing column(s): {', '.join(sorted(missing))}")

        jobs: list[Job] = []
        used: set[Path] = set()
        for line, raw in enumerate(reader, start=2):
            row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items()}
            if not any(row.values()):
                continue  # skip blank lines
            try:
                start, end = parse_timestamp(row["start"]), parse_timestamp(row["end"])
            except ValueError as e:
                raise ClipKitError(f"{csv_path.name} line {line}: {e}") from None
            if end <= start:
                raise ClipKitError(f"{csv_path.name} line {line}: end must be after start")

            source = Path(row["input"]).expanduser()
            source = source if source.is_absolute() else base / source
            title = row.get("title", "")

            if row.get("output"):
                output = Path(row["output"]).expanduser()
                output = output if output.is_absolute() else out_dir / output
            else:
                output = out_dir / f"{len(jobs) + 1:02d}-{slugify(title or source.stem)}.mp4"
            if output in used:
                raise ClipKitError(
                    f"{csv_path.name} line {line}: two clips would both be saved as {output.name}"
                )
            used.add(output)

            jobs.append(
                Job(
                    input=source,
                    output=output,
                    start=start,
                    end=end,
                    title=title,
                    watermark=watermark,
                    layout=layout,
                    font=font,
                )
            )
    if not jobs:
        raise ClipKitError(f"{csv_path.name} has no clips in it")
    return jobs
