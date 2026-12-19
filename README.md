# ClipKit

[![CI](https://github.com/ZEMPYX/clipkit/actions/workflows/ci.yml/badge.svg)](https://github.com/ZEMPYX/clipkit/actions/workflows/ci.yml)

A command-line tool that turns horizontal stream clips into vertical shorts for TikTok, YouTube Shorts and Instagram Reels. Give it a VOD and a start and end time, and it cuts the moment, reframes it to 1080×1920, puts a headline above the video, and adds your @handle as a watermark.

![Before and after: a 16:9 source, the blur layout, and the crop layout](docs/before-after.jpg)

*Left: the 16:9 source. Middle: `--layout blur`. Right: `--layout crop`.*

## Why

Clipping a stream means doing the same edit over and over: trim, reframe to vertical, add a title, add your handle. In an editor that's a few minutes per clip. ClipKit makes it one command per clip, or one command for a whole list.

## Install

Needs Python 3.10+ and [ffmpeg](https://ffmpeg.org/download.html) on your PATH.

```bash
git clone https://github.com/ZEMPYX/clipkit
cd clipkit
pip install -e .
```

## Use it

**One clip:**

```bash
clipkit vertical stream.mp4 --start 1:12:05 --end 1:12:41 \
  --title "He did NOT expect that ending" --watermark @zempyxclips
```

That writes `stream_vertical.mp4`. Use `-o` to name the output.

**A whole stream's worth of clips** from a CSV (see [`examples/clips.csv`](examples/clips.csv)):

```csv
input,start,end,title
stream.mp4,1:12:05,1:12:41,He did NOT expect that ending
stream.mp4,2:03:10,2:03:38,Clutch 1v4 in the final circle
```

```bash
clipkit batch clips.csv --watermark @zempyxclips --out-dir clips/
```

The output looks like this (times vary):

```
[1/2] 01-he-did-not-expect-that-ending.mp4  done in 6.2s
[2/2] 02-clutch-1v4-in-the-final-circle.mp4  done in 5.1s
2 of 2 clips made.
```

The whole CSV is checked before anything renders, so a typo in a timestamp is caught straight away. If one clip then fails to render (say, its video file is missing), the rest still get made, and the command exits with an error so scripts notice.

**Other options**

| Option | What it does |
|---|---|
| `--layout blur` | Default. The whole frame, centred over a blurred, zoomed copy of itself. Best for gameplay. |
| `--layout crop` | Fills the screen by cropping the centre. Best when the action or the face is in the middle. |
| `--font file.ttf` | Font for the title and watermark. Defaults to a bold system font. |
| `--crf 18` | Quality, 0 to 51, lower is better. Default 20. |
| `--dry-run` | Prints the ffmpeg command instead of running it. |
| `clipkit info file.mp4` | Shows size, length and whether there's audio. |

Timestamps can be `SS`, `MM:SS` or `HH:MM:SS`, with decimals if you need them (`1:12:05.5`).

## How it works

ClipKit reads the video with `ffprobe`, builds an ffmpeg filter graph and runs ffmpeg once per clip. For the blur layout:

```
[0:v] split ─┬─ scale to cover ¼-size frame → crop → blur → scale up → darken ─┐
             └─ scale to fit 1080 wide ──────────────────────────────────────── overlay (centred)
                                                                                    → title lines → watermark → H.264
```

A few details worth knowing:

- **Titles are never escaped into the filter string.** ffmpeg's `drawtext` treats `:`, `'`, `%`, `[` and `\` as special, so a title like `100% insane: he said 'no'` usually breaks hand-built commands. ClipKit writes each line to a small text file and points `drawtext` at it with `expansion=none`, so any title works as typed.
- **No path escaping either.** ffmpeg runs inside a temporary folder that holds the font and text files under plain names, which avoids the classic Windows `C:\` escaping bugs in filter graphs.
- **The blur is done at quarter size** and scaled back up. Blurring a full 1080×1920 frame is the slowest step otherwise, and at this blur strength you can't tell the difference.
- **Text stays out of the app's way.** The title clears TikTok's top tabs, and the watermark sits above the area where TikTok and Reels draw captions and buttons.
- **Long titles shrink** to a smaller font and wrap to at most three lines, ending in "…" if they still don't fit.
- **Phone footage** recorded with a rotation flag is measured the right way round, and sources that are already vertical work too.
- **Fast, accurate trimming:** `-ss` goes before `-i`, which seeks quickly and is frame-accurate because the clip is re-encoded.

## Development

```bash
pip install -e ".[dev]"
pytest          # unit tests, plus end-to-end tests that render real video
ruff check .
```

The end-to-end tests generate short test videos with ffmpeg, render them through the CLI, and check the output with ffprobe: 1080×1920, the right length, audio kept or absent as expected. They're skipped automatically if ffmpeg isn't installed. CI runs everything on Python 3.10 and 3.13.

```
src/clipkit/
  cli.py        argument parsing and the vertical / batch / info commands
  render.py     ffprobe, the filter graph, and running ffmpeg
  batch.py      reading the CSV
  text.py       title wrapping and file names
  timecode.py   parsing 1:12:05-style timestamps
  fonts.py      finding a bold font on Windows, macOS and Linux
```

## Built with

I built this with Claude as an AI pair programmer.

## License

MIT
