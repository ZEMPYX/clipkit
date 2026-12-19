"""Builds and runs the ffmpeg command that turns a clip into a vertical short."""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from clipkit.fonts import find_font
from clipkit.text import title_layout
from clipkit.timecode import format_timestamp

WIDTH, HEIGHT = 1080, 1920
Layout = Literal["blur", "crop"]


class ClipKitError(RuntimeError):
    """An error with a message that's safe to show the user as-is."""


@dataclass(frozen=True)
class VideoInfo:
    width: int
    height: int
    duration: float
    has_audio: bool


@dataclass(frozen=True)
class Job:
    input: Path
    output: Path
    start: float | None = None
    end: float | None = None
    title: str = ""
    watermark: str = ""
    layout: Layout = "blur"
    font: Path | None = None
    crf: int = 20
    preset: str = "veryfast"


@dataclass
class Plan:
    """Everything needed to run ffmpeg: the arguments plus the small text files they refer to."""

    args: list[str]
    files: dict[str, str] = field(default_factory=dict)


def require_ffmpeg() -> None:
    missing = [tool for tool in ("ffmpeg", "ffprobe") if shutil.which(tool) is None]
    if missing:
        raise ClipKitError(
            f"{' and '.join(missing)} not found. Install ffmpeg (https://ffmpeg.org/download.html) "
            "and make sure it's on your PATH."
        )


def probe(path: Path) -> VideoInfo:
    """Reads a video's size, length and whether it has sound, using ffprobe."""
    if not path.is_file():
        raise ClipKitError(f"input file not found: {path}")
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise ClipKitError(f"couldn't read {path.name}: {result.stderr.strip() or 'unknown error'}")
    data = json.loads(result.stdout)
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    if video is None:
        raise ClipKitError(f"{path.name} has no video stream")
    width, height = int(video["width"]), int(video["height"])
    # Phone videos often store portrait footage as landscape plus a rotation flag.
    rotation = _rotation(video)
    if rotation in (90, 270):
        width, height = height, width
    duration = float(data.get("format", {}).get("duration") or video.get("duration") or 0)
    has_audio = any(s.get("codec_type") == "audio" for s in data.get("streams", []))
    return VideoInfo(width, height, duration, has_audio)


def _rotation(stream: dict) -> int:
    for side in stream.get("side_data_list", []):
        if "rotation" in side:
            return abs(int(side["rotation"])) % 360
    tag = stream.get("tags", {}).get("rotate")
    return abs(int(tag)) % 360 if tag else 0


def foreground_height(info: VideoInfo) -> int:
    """Height of the sharp video in the middle of the blur layout."""
    scale = min(WIDTH / info.width, HEIGHT / info.height)
    return int(round(info.height * scale / 2) * 2)


def _drawtext(textfile: str, size: int, y: str, *, box: bool = False, alpha: float = 1.0) -> str:
    """One centred line of text. Text comes from a file, so titles never need escaping."""
    opts = [
        "fontfile=font.ttf",
        f"textfile={textfile}",
        "expansion=none",  # a "%" in a title stays a "%"
        f"fontsize={size}",
        f"fontcolor=white@{alpha}",
        "borderw=4",
        "bordercolor=black@0.6",
        "x=(w-text_w)/2",
        f"y={y}",
    ]
    if box:
        opts += ["box=1", "boxcolor=black@0.45", f"boxborderw={size // 4}"]
    return "drawtext=" + ":".join(opts)


def build_plan(job: Job, info: VideoInfo) -> Plan:
    """Works out the filters and ffmpeg arguments for one clip, without running anything."""
    files: dict[str, str] = {}

    if job.layout == "blur":
        fg_h = foreground_height(info)
        # Blur at quarter size, then scale up: far faster than blurring the full frame.
        chains = [
            "[0:v]split=2[bg][fg]",
            f"[bg]scale={WIDTH // 4}:{HEIGHT // 4}:force_original_aspect_ratio=increase,"
            f"crop={WIDTH // 4}:{HEIGHT // 4},boxblur=12:2,scale={WIDTH}:{HEIGHT},"
            "eq=brightness=-0.12[bgb]",
            f"[fg]scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease[fgs]",
            "[bgb][fgs]overlay=(W-w)/2:(H-h)/2[base]",
        ]
        band = (HEIGHT - fg_h) // 2  # empty space above the video
        watermark_y = HEIGHT - band + 40  # just under the video
    elif job.layout == "crop":
        chains = [
            f"[0:v]scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,crop={WIDTH}:{HEIGHT}[base]"
        ]
        band = 0
        watermark_y = HEIGHT - 560  # above the caption area TikTok and Reels draw over
    else:
        raise ClipKitError(f"unknown layout: {job.layout}")

    overlays: list[str] = []
    lines, size = title_layout(job.title)
    if lines:
        line_h = int(size * 1.25)
        block_h = line_h * len(lines)
        # Centre the title in the space above the video, or near the top on a box if there's no room.
        boxed = band < block_h + 120
        top = 220 if boxed else (band - block_h) // 2  # 220px clears the app's top tabs
        for i, line in enumerate(lines):
            name = f"title{i}.txt"
            files[name] = line
            overlays.append(_drawtext(name, size, str(top + i * line_h), box=boxed))
    if job.watermark.strip():
        files["watermark.txt"] = job.watermark.strip()
        overlays.append(_drawtext("watermark.txt", 44, str(watermark_y), alpha=0.85))

    tail = ",".join([*overlays, "setsar=1", "format=yuv420p"])
    chains.append(f"[base]{tail}[out]")
    filtergraph = ";".join(chains)

    args = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
    if job.start:
        args += ["-ss", format_timestamp(job.start)]  # before -i: fast, frame-accurate seek
    args += ["-i", str(job.input.resolve())]
    if job.end is not None:
        args += ["-t", format_timestamp(job.end - (job.start or 0))]
    args += ["-filter_complex", filtergraph, "-map", "[out]"]
    if info.has_audio:
        args += ["-map", "0:a:0", "-c:a", "aac", "-b:a", "160k"]
    args += [
        "-c:v", "libx264", "-preset", job.preset, "-crf", str(job.crf),
        "-movflags", "+faststart",
        str(job.output.resolve()),
    ]  # fmt: skip
    return Plan(args=args, files=files)


def validate(job: Job, info: VideoInfo) -> None:
    if job.start is not None and job.start >= info.duration > 0:
        raise ClipKitError(
            f"start {format_timestamp(job.start)} is past the end of the video "
            f"({format_timestamp(info.duration)})"
        )
    if job.end is not None and job.end <= (job.start or 0):
        raise ClipKitError("end must be after start")
    if job.input.resolve() == job.output.resolve():
        raise ClipKitError("output would overwrite the input; choose a different output name")
    if not 0 <= job.crf <= 51:
        raise ClipKitError("crf must be between 0 and 51 (lower is higher quality)")


def render(job: Job, *, dry_run: bool = False) -> list[str]:
    """Renders one clip. Returns the ffmpeg arguments that were (or, with dry_run, would be) run."""
    require_ffmpeg()
    info = probe(job.input)
    validate(job, info)
    plan = build_plan(job, info)
    if dry_run:
        return plan.args

    job.output.parent.mkdir(parents=True, exist_ok=True)
    # ffmpeg runs inside a temp folder holding the font and text files under plain names,
    # which sidesteps filter escaping of paths like C:\Users\... entirely.
    with tempfile.TemporaryDirectory(prefix="clipkit-") as tmp:
        tmpdir = Path(tmp)
        if plan.files:
            shutil.copyfile(find_font(job.font), tmpdir / "font.ttf")
        for name, content in plan.files.items():
            (tmpdir / name).write_text(content, encoding="utf-8")
        result = subprocess.run(plan.args, cwd=tmpdir, capture_output=True, text=True)
    if result.returncode != 0:
        raise ClipKitError(f"ffmpeg failed on {job.input.name}:\n{result.stderr.strip()}")
    return plan.args
