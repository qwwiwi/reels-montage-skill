#!/usr/bin/env python3
"""A story from a round video (a Telegram video circle): dark slide, title plate above, the circle, subtitles below.

Usage:
    python3 circle_subtitles.py --video circle.mp4 --captions captions.json --out story.mp4

Captions: ``{"title": ["порядок в загрузках", "за один вечер"], "captions": [{"start": 0, "text": "первая строка|вторая
строка"}]}``. A caption stays until the next one starts; ``|`` breaks the line. The words are the spoken ones: check
unclear places, never guess. The sound is the video's own, set to -15 LUFS.
"""

from __future__ import annotations

import argparse
import json
import logging
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import plates

LOG = logging.getLogger("circle_subtitles")

W, H = plates.W, plates.H
CIRCLE, CIRCLE_X, CIRCLE_Y = 820, 130, 522
TITLE_Y = 280
CAPTION_Y, CAPTION_LINE_H, CAPTION_SIZE = 1410, 70, 60  # centre of the first line
CAPTION_BOTTOM = 1520  # Instagram's interface covers everything below
MAX_CAPTION_W = 960
MAX_TITLE_LINES = 2  # a third line would reach under the circle
MAX_CAPTION_LINES = 2  # a third line would reach under the interface
SLIDE = (24, 24, 27)


def probe_duration(path: Path) -> float:
    """Media duration in seconds."""
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         check=True, capture_output=True, text=True).stdout
    return float(out.strip())


def caption_spans(captions: list[dict], duration: float) -> list[tuple[str, float]]:
    """(text, seconds on screen) for every piece of the video, an empty text before the first caption.

    Raises:
        SystemExit: no captions, starts that do not rise or lie outside the video.
    """
    starts = [float(c["start"]) for c in captions]
    if not starts or starts[0] < 0 or starts[-1] >= duration or any(b <= a for a, b in zip(starts, starts[1:])):
        raise SystemExit(f"Every caption start must rise and lie inside the video ({duration:.1f} s): {starts}")
    spans = [("", starts[0])] if starts[0] > 0 else []
    for caption, start, end in zip(captions, starts, starts[1:] + [duration]):
        spans.append((str(caption["text"]), end - start))
    return spans


def caption_frame(base: Image.Image, text: str, face: ImageFont.FreeTypeFont) -> Image.Image:
    """The slide with one caption drawn between the circle and the interface zone.

    Raises:
        SystemExit: more than two lines, a line too wide, or the block does not fit (a very tall --font).
    """
    im = base.copy()
    draw = ImageDraw.Draw(im)
    lines = text.split("|") if text else []
    if len(lines) > MAX_CAPTION_LINES:
        raise SystemExit(f"В субтитре не больше двух строк – разбейте на два субтитра: {text!r}")
    for i, line in enumerate(lines):
        if draw.textlength(line, font=face) > MAX_CAPTION_W:
            raise SystemExit(f"Line is too wide, break it with |: {line!r}")
        at = (W / 2, CAPTION_Y + i * CAPTION_LINE_H)
        _, top, _, bottom = draw.textbbox(at, line, font=face, anchor="mm")
        if top < CIRCLE_Y + CIRCLE or bottom > CAPTION_BOTTOM:
            raise SystemExit(f"Субтитр не помещается между кружком и y={CAPTION_BOTTOM} – возьмите другой --font: "
                             f"{line!r}")
        draw.text(at, line, font=face, fill="white", anchor="mm")
    return im


def circle_mask() -> Image.Image:
    """Antialiased round mask of the circle."""
    big = Image.new("L", (CIRCLE * 2, CIRCLE * 2), 0)
    ImageDraw.Draw(big).ellipse((0, 0, CIRCLE * 2 - 1, CIRCLE * 2 - 1), fill=255)
    return big.resize((CIRCLE, CIRCLE), Image.LANCZOS)


def build(video: Path, spec: dict, out: Path, font: Path) -> None:
    """Draw the caption frames and compose the story with ffmpeg."""
    duration = probe_duration(video)
    spans = caption_spans(spec["captions"], duration)
    base = Image.new("RGB", (W, H), SLIDE)
    if spec.get("title"):
        if len(spec["title"]) > MAX_TITLE_LINES and isinstance(spec["title"], list):
            raise SystemExit(f"The title is at most {MAX_TITLE_LINES} lines, the circle would cover the rest")
        base = plates.plate(base, spec["title"], TITLE_Y, font)
    face = ImageFont.truetype(str(font), CAPTION_SIZE)
    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        lines: list[str] = []
        for i, (text, seconds) in enumerate(spans):
            caption_frame(base, text, face).save(work / f"cap{i:03d}.png")
            lines.append(f"file 'cap{i:03d}.png'\nduration {seconds:.3f}")
        lines.append(f"file 'cap{len(spans) - 1:03d}.png'")  # the concat demuxer needs the last file twice
        (work / "caps.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        circle_mask().save(work / "mask.png")
        graph = (f"[0:v]fps=30[bg];[1:v]scale={CIRCLE}:{CIRCLE}:force_original_aspect_ratio=increase,"
                 f"crop={CIRCLE}:{CIRCLE},format=rgba[sq];[2:v]format=gray[m];[sq][m]alphamerge[round];"
                 f"[bg][round]overlay={CIRCLE_X}:{CIRCLE_Y},format=yuv420p[v]")
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(work / "caps.txt"),
             "-i", str(video), "-loop", "1", "-i", str(work / "mask.png"), "-filter_complex", graph,
             "-map", "[v]", "-map", "1:a:0?", "-af", "loudnorm=I=-15", "-ar", "48000", "-t", f"{duration:.3f}",
             "-c:v", "libx264", "-crf", "20", "-preset", "medium", "-c:a", "aac", "-b:a", "160k",
             "-movflags", "+faststart", str(out)],
            check=True,
        )


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--video", type=Path, required=True, help="the round (square) video with sound")
    parser.add_argument("--captions", type=Path, required=True, help="JSON: title and timed captions")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--font", type=Path, default=None, help="bold .ttf/.ttc with Cyrillic")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if not args.video.is_file():
        raise SystemExit(f"Video not found: {args.video}")
    try:
        spec = json.loads(args.captions.read_text(encoding="utf-8"))
        build(args.video, spec, args.out, plates.find_font(args.font))
    except (KeyError, ValueError, TypeError) as exc:
        raise SystemExit(f"{args.captions}: bad captions file ({type(exc).__name__}: {exc})") from exc
    LOG.info("done: %s", args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
