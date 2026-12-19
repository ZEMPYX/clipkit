"""End-to-end tests that really run ffmpeg on generated video."""

from pathlib import Path

from conftest import make_video, needs_ffmpeg

from clipkit.cli import main
from clipkit.render import probe

pytestmark = needs_ffmpeg


def test_vertical_with_title_and_watermark(landscape_video: Path, tmp_path: Path):
    out = tmp_path / "short.mp4"
    code = main([
        "vertical", str(landscape_video), "-o", str(out),
        "--start", "1", "--end", "3",
        "--title", "100% insane: he said 'no' [clip]", "--watermark", "@zempyxclips",
    ])  # fmt: skip
    assert code == 0
    info = probe(out)
    assert (info.width, info.height) == (1080, 1920)
    assert abs(info.duration - 2) < 0.15
    assert info.has_audio


def test_crop_layout_without_audio(tmp_path: Path):
    src = make_video(tmp_path / "silent.mp4", seconds=2, audio=False)
    out = tmp_path / "cropped.mp4"
    assert main(["vertical", str(src), "-o", str(out), "--layout", "crop"]) == 0
    info = probe(out)
    assert (info.width, info.height) == (1080, 1920)
    assert not info.has_audio


def test_already_vertical_source(tmp_path: Path):
    src = make_video(tmp_path / "phone.mp4", size="720x1280", seconds=1)
    out = tmp_path / "out.mp4"
    assert main(["vertical", str(src), "-o", str(out), "--title", "Phone clip"]) == 0
    assert (probe(out).width, probe(out).height) == (1080, 1920)


def test_batch(landscape_video: Path, tmp_path: Path):
    csv_file = tmp_path / "clips.csv"
    csv_file.write_text(
        f"input,start,end,title\n{landscape_video},0,1,First one\n{landscape_video},2,3.5,Second one\n",
        encoding="utf-8",
    )
    out_dir = tmp_path / "out"
    assert main(["batch", str(csv_file), "--out-dir", str(out_dir), "--watermark", "@me"]) == 0
    made = sorted(p.name for p in out_dir.iterdir())
    assert made == ["01-first-one.mp4", "02-second-one.mp4"]
    assert abs(probe(out_dir / made[1]).duration - 1.5) < 0.15


def test_friendly_errors(landscape_video: Path, tmp_path: Path, capsys):
    assert main(["vertical", str(tmp_path / "nope.mp4")]) == 1
    assert "input file not found" in capsys.readouterr().err

    assert main(["vertical", str(landscape_video), "--start", "30"]) == 1
    assert "past the end" in capsys.readouterr().err


def test_dry_run_prints_command(landscape_video: Path, tmp_path: Path, capsys):
    out = tmp_path / "never.mp4"
    assert main(["vertical", str(landscape_video), "-o", str(out), "--dry-run"]) == 0
    assert capsys.readouterr().out.startswith("ffmpeg ")
    assert not out.exists()


def test_batch_keeps_going_after_a_failed_clip(landscape_video: Path, tmp_path: Path, capsys):
    csv_file = tmp_path / "clips.csv"
    csv_file.write_text(
        f"input,start,end,title\nmissing.mp4,0,1,Lost\n{landscape_video},0,1,Kept\n",
        encoding="utf-8",
    )
    out_dir = tmp_path / "out"
    assert main(["batch", str(csv_file), "--out-dir", str(out_dir)]) == 1
    assert [p.name for p in out_dir.iterdir()] == ["02-kept.mp4"]
    output = capsys.readouterr()
    assert "input file not found" in output.err
    assert "1 of 2 clips made." in output.out
