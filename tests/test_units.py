from pathlib import Path

import pytest

from clipkit.batch import read_jobs
from clipkit.render import ClipKitError, Job, VideoInfo, build_plan, foreground_height, validate
from clipkit.text import slugify, title_layout, wrap_title
from clipkit.timecode import format_timestamp, parse_timestamp

HD = VideoInfo(width=1920, height=1080, duration=600, has_audio=True)


# ---------- timecodes ----------


@pytest.mark.parametrize(
    ("text", "seconds"),
    [("90", 90), ("1:30", 90), ("01:02:03", 3723), ("0:00:01.5", 1.5), (" 12.25 ", 12.25)],
)
def test_parse_timestamp(text, seconds):
    assert parse_timestamp(text) == seconds


@pytest.mark.parametrize("bad", ["", "abc", "1:2:3:4", "1:75", "-5", "1:60:00"])
def test_parse_timestamp_rejects_junk(bad):
    with pytest.raises(ValueError):
        parse_timestamp(bad)


def test_format_timestamp_round_trips():
    assert format_timestamp(3723.5) == "1:02:03.500"
    assert parse_timestamp(format_timestamp(4805.25)) == 4805.25


# ---------- titles ----------


def test_wrap_title_keeps_words_whole():
    assert wrap_title("He did NOT expect that ending at all", max_chars=16) == [
        "He did NOT",
        "expect that",
        "ending at all",
    ]


def test_wrap_title_truncates_with_ellipsis():
    lines = wrap_title("one two three four five six seven eight nine ten", max_chars=10, max_lines=2)
    assert len(lines) == 2
    assert lines[-1].endswith("…")
    assert all(len(line) <= 10 for line in lines)


def test_long_titles_get_a_smaller_font():
    short_lines, short_size = title_layout("Clutch 1v4")
    long_lines, long_size = title_layout("The comeback nobody saw coming in the final circle of the night")
    assert short_lines == ["Clutch 1v4"]
    assert long_size < short_size
    assert len(long_lines) <= 3


def test_slugify():
    assert slugify("Clix's CRAZY 1v4!!") == "clixs-crazy-1v4"
    assert slugify("Ünïcödé café") == "unicode-cafe"
    assert slugify("!!!") == "clip"


# ---------- ffmpeg plan ----------


def test_foreground_height_for_16_9():
    assert foreground_height(HD) == 608  # 1080 * 9/16 = 607.5, rounded to an even number


def test_blur_plan_has_title_watermark_and_trim(tmp_path: Path):
    job = Job(
        input=tmp_path / "in.mp4",
        output=tmp_path / "out.mp4",
        start=90,
        end=125,
        title="Clutch 1v4",
        watermark="@zempyxclips",
    )
    plan = build_plan(job, HD)
    graph = plan.args[plan.args.index("-filter_complex") + 1]
    assert "boxblur" in graph and "overlay=(W-w)/2:(H-h)/2" in graph
    assert "textfile=title0.txt" in graph and "textfile=watermark.txt" in graph
    assert "expansion=none" in graph
    assert plan.files == {"title0.txt": "Clutch 1v4", "watermark.txt": "@zempyxclips"}
    assert plan.args[plan.args.index("-ss") + 1] == "0:01:30.000"
    assert plan.args[plan.args.index("-t") + 1] == "0:00:35.000"
    assert plan.args[plan.args.index("0:a:0") - 1 : plan.args.index("0:a:0") + 1] == ["-map", "0:a:0"]


def test_title_with_special_characters_is_not_escaped_into_the_graph(tmp_path: Path):
    title = "100% insane: he said 'no', then [left]"
    plan = build_plan(Job(input=tmp_path / "a.mp4", output=tmp_path / "b.mp4", title=title), HD)
    graph = plan.args[plan.args.index("-filter_complex") + 1]
    assert "insane" not in graph  # the text lives in files, not in the filter string
    assert " ".join(plan.files[n] for n in sorted(plan.files)) == title


def test_crop_plan_and_no_audio(tmp_path: Path):
    silent = VideoInfo(width=1280, height=720, duration=10, has_audio=False)
    plan = build_plan(Job(input=tmp_path / "a.mp4", output=tmp_path / "b.mp4", layout="crop"), silent)
    graph = plan.args[plan.args.index("-filter_complex") + 1]
    assert "crop=1080:1920" in graph and "boxblur" not in graph
    assert "0:a:0" not in plan.args
    assert "-ss" not in plan.args and "-t" not in plan.args
    assert plan.files == {}


def test_validate_catches_bad_jobs(tmp_path: Path):
    src = tmp_path / "a.mp4"
    with pytest.raises(ClipKitError, match="after start"):
        validate(Job(input=src, output=tmp_path / "b.mp4", start=10, end=5), HD)
    with pytest.raises(ClipKitError, match="past the end"):
        validate(Job(input=src, output=tmp_path / "b.mp4", start=601), HD)
    with pytest.raises(ClipKitError, match="overwrite"):
        validate(Job(input=src, output=src), HD)


# ---------- batch CSV ----------


def test_read_jobs(tmp_path: Path):
    csv_file = tmp_path / "clips.csv"
    csv_file.write_text(
        "input,start,end,title,output\nvod.mp4,1:00,1:30,Clutch 1v4,\n\nvod.mp4,2:00,2:20,,custom.mp4\n",
        encoding="utf-8",
    )
    jobs = read_jobs(csv_file, out_dir=tmp_path / "out", watermark="@me")
    assert [j.output.name for j in jobs] == ["01-clutch-1v4.mp4", "custom.mp4"]
    assert jobs[0].input == tmp_path / "vod.mp4"
    assert (jobs[0].start, jobs[0].end) == (60, 90)
    assert all(j.watermark == "@me" for j in jobs)


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("input,start\nvod.mp4,1:00\n", "missing column"),
        ("input,start,end\nvod.mp4,2:00,1:00\n", "line 2: end must be after start"),
        ("input,start,end\nvod.mp4,soon,1:00\n", "line 2: not a timestamp"),
        ("input,start,end\n", "no clips"),
        ("input,start,end,output\nvod.mp4,0,5,a.mp4\nvod.mp4,5,9,a.mp4\n", "both be saved"),
    ],
)
def test_read_jobs_errors(tmp_path: Path, content: str, message: str):
    csv_file = tmp_path / "clips.csv"
    csv_file.write_text(content, encoding="utf-8")
    with pytest.raises(ClipKitError, match=message):
        read_jobs(csv_file, out_dir=tmp_path)
