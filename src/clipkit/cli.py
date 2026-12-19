"""Command-line interface: `clipkit vertical`, `clipkit batch` and `clipkit info`."""

from __future__ import annotations

import argparse
import shlex
import sys
import time
from pathlib import Path

from clipkit import __version__
from clipkit.batch import read_jobs
from clipkit.fonts import FontNotFoundError
from clipkit.render import ClipKitError, Job, probe, render, require_ffmpeg
from clipkit.timecode import format_timestamp, parse_timestamp


def _timestamp(value: str) -> float:
    try:
        return parse_timestamp(value)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from None


def _add_style_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("--watermark", default="", help="small text at the bottom, e.g. @yourhandle")
    p.add_argument(
        "--layout",
        choices=["blur", "crop"],
        default="blur",
        help="blur: whole frame over a blurred copy (default). crop: fill the screen from the centre",
    )
    p.add_argument("--font", type=Path, help="font file for text (defaults to a bold system font)")
    p.add_argument("--dry-run", action="store_true", help="print the ffmpeg command instead of running it")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="clipkit",
        description="Turn horizontal stream clips into 1080x1920 vertical shorts.",
    )
    parser.add_argument("--version", action="version", version=f"clipkit {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    v = sub.add_parser("vertical", help="make one vertical clip")
    v.add_argument("input", type=Path, help="source video")
    v.add_argument("-o", "--output", type=Path, help="output file (default: <input>_vertical.mp4)")
    v.add_argument("--start", type=_timestamp, help="where to start, e.g. 1:20:05")
    v.add_argument("--end", type=_timestamp, help="where to stop, e.g. 1:20:40")
    v.add_argument("--title", default="", help="headline shown above the video")
    v.add_argument("--crf", type=int, default=20, help="quality, 0-51, lower is better (default 20)")
    _add_style_options(v)

    b = sub.add_parser("batch", help="cut many clips listed in a CSV file")
    b.add_argument("csv", type=Path, help="CSV with columns input,start,end[,title,output]")
    b.add_argument(
        "--out-dir", type=Path, default=Path("clips"), help="where to save clips (default ./clips)"
    )
    _add_style_options(b)

    i = sub.add_parser("info", help="show a video's size, length and audio")
    i.add_argument("input", type=Path)
    return parser


def _run_jobs(jobs: list[Job], dry_run: bool) -> int:
    failures = 0
    for n, job in enumerate(jobs, start=1):
        label = f"[{n}/{len(jobs)}] {job.output.name}"
        started = time.monotonic()
        try:
            args = render(job, dry_run=dry_run)
        except (ClipKitError, FontNotFoundError) as e:
            failures += 1
            print(f"{label}  failed: {e}", file=sys.stderr)
            continue
        if dry_run:
            print(shlex.join(args))
        else:
            print(f"{label}  done in {time.monotonic() - started:.1f}s")
    if len(jobs) > 1 and not dry_run:
        print(f"{len(jobs) - failures} of {len(jobs)} clips made.")
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        require_ffmpeg()
        if args.command == "info":
            info = probe(args.input)
            print(
                f"{args.input.name}: {info.width}x{info.height}, {format_timestamp(info.duration)}, "
                f"{'with' if info.has_audio else 'no'} audio"
            )
            return 0

        if args.command == "vertical":
            output = args.output or args.input.with_name(f"{args.input.stem}_vertical.mp4")
            jobs = [
                Job(
                    input=args.input,
                    output=output,
                    start=args.start,
                    end=args.end,
                    title=args.title,
                    watermark=args.watermark,
                    layout=args.layout,
                    font=args.font,
                    crf=args.crf,
                )
            ]
        else:
            jobs = read_jobs(
                args.csv, out_dir=args.out_dir, watermark=args.watermark, layout=args.layout, font=args.font
            )
        return _run_jobs(jobs, args.dry_run)
    except (ClipKitError, FontNotFoundError) as e:
        print(f"clipkit: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
