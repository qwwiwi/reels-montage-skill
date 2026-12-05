#!/usr/bin/env python3
"""Speed up the frozen cut BEFORE the graphics (owner 02.12.2026).

«нужно ускорять обычное видео после вырезки, а уже потом на ускоренное делать анимационный монтаж – тогда не будет
дёргано». The order of a reel is now: cut (jump cuts done, no graphics) -> x1.4 -> graphics, captions and the hook built
on the sped-up timeline at normal animation speed -> loudness. Graphics are never sped up.

The script writes:

* the sped-up cut: ``setpts=PTS/F`` + ``atempo=F`` (pitch kept), 30 fps, 48 kHz;
* the words of the unsped cut with every time divided by ``F`` (the recogniser hears sped-up speech worse, so the
  words are recognised and proofread on the normal cut and only re-timed here); ``duration`` is the probed length of
  the sped-up file and no word ends after it.

Run ``measure_head.py`` on the sped-up cut afterwards (head times follow the new timeline). Plan anchors are words,
but their windows and offsets are seconds (``after``, ``before``, ``plus``, a numeric ``at`` / ``show_at``, a numeric
shot ``from`` / ``to``): ``--plan`` re-times those too, otherwise an ``after: 37.0`` written for the unsped cut points
past the end of the sped-up one (rebuild of the ads, 02.12.2026).

Usage:
    python3 speed_first.py --cut cut.mp4 --words words.json --out-cut cut-x1.4.mp4 --out-words words-x1.4.json \
        [--plan plan.json --out-plan plan-x1.4.json]
"""

from __future__ import annotations

import argparse
import json
import logging
import subprocess
import sys
from pathlib import Path

LOG = logging.getLogger("speed_first")
FACTOR = 1.4  # owner standard since 02.12.2026
FPS = 30
AUDIO_RATE = 48000


def speed_command(cut: Path, out: Path, factor: float = FACTOR) -> list[str]:
    """ffmpeg command that speeds up video and audio of ``cut`` by ``factor`` (pitch kept)."""
    if not 0.5 <= factor <= 2.0:  # one atempo stage covers 0.5..2.0
        raise ValueError(f"factor {factor} outside 0.5..2.0")
    return ["ffmpeg", "-v", "error", "-y", "-i", str(cut),
            # atempo ends the audio up to ~60 ms before the video; apad + -shortest keep both streams the same length
            # (the post-render check compares the reel's audio with the cut's and allows 40 ms)
            "-filter_complex", f"[0:v]setpts=PTS/{factor:g}[v];[0:a]atempo={factor:g},apad[a]",
            "-map", "[v]", "-map", "[a]", "-shortest", "-r", str(FPS), "-c:v", "libx264", "-crf", "16", "-preset", "medium",
            "-c:a", "aac", "-b:a", "192k", "-ar", str(AUDIO_RATE), "-movflags", "+faststart", str(out)]


def scale_words(payload: dict[str, object], factor: float, duration: float) -> dict[str, object]:
    """Words JSON of the unsped cut re-timed to the sped-up file (times / ``factor``, clamped to ``duration``)."""
    raw = payload.get("words")
    if not isinstance(raw, list):
        raise ValueError("words JSON has no «words» list")
    words = []
    for w in raw:
        if not isinstance(w, dict):
            raise ValueError(f"bad word entry {w!r}")
        start = min(round(float(w["start"]) / factor, 3), duration)
        end = min(max(round(float(w["end"]) / factor, 3), start), duration)
        words.append({**w, "start": start, "end": end})
    return {**payload, "duration": duration, "speed": factor, "words": words}


PLAN_TIME_KEYS = frozenset({"after", "before", "plus", "at", "show_at"})  # seconds wherever they hold a number
SHOT_TIME_KEYS = frozenset({"from", "to"})  # seconds only in a shot (``meters[].from`` is a percentage)


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _scale_node(node: object, factor: float, shot: bool = False) -> object:
    if isinstance(node, dict):
        return {k: round(v / factor, 3) if _is_number(v) and (k in PLAN_TIME_KEYS or (shot and k in SHOT_TIME_KEYS))
                else _scale_node(v, factor) for k, v in node.items()}
    if isinstance(node, list):
        return [_scale_node(v, factor, shot) for v in node]
    return node


def scale_plan(plan: dict[str, object], factor: float) -> dict[str, object]:
    """Plan of the unsped cut re-timed to the sped-up file: every number that is a time is divided by ``factor``.

    Word tokens, counts, percentages, coordinates and ``cps`` stay as they are.
    """
    return {k: _scale_node(v, factor, shot=(k == "shots")) for k, v in plan.items()}


def probe_duration(path: Path) -> float:
    """Media duration in seconds (ffprobe)."""
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         check=True, capture_output=True, text=True).stdout.strip()
    return float(out)


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cut", type=Path, required=True, help="frozen cut, jump cuts done, no graphics")
    ap.add_argument("--words", type=Path, required=True, help="proofread words of the unsped cut")
    ap.add_argument("--out-cut", type=Path, required=True)
    ap.add_argument("--out-words", type=Path, required=True)
    ap.add_argument("--factor", type=float, default=FACTOR)
    ap.add_argument("--plan", type=Path, help="plan written on the unsped cut (optional)")
    ap.add_argument("--out-plan", type=Path, help="where the re-timed plan goes (with --plan)")
    args = ap.parse_args(argv)
    if (args.plan is None) != (args.out_plan is None):
        ap.error("--plan and --out-plan go together")
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if not args.cut.is_file() or not args.words.is_file():
        LOG.error("missing input: %s or %s", args.cut, args.words)
        return 2
    payload = json.loads(args.words.read_text(encoding="utf-8"))
    if payload.get("speed"):
        LOG.error("%s is already re-timed (speed %s): never speed up twice", args.words, payload["speed"])
        return 2
    before = probe_duration(args.cut)
    args.out_cut.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(speed_command(args.cut, args.out_cut, args.factor), check=True)
    after = probe_duration(args.out_cut)
    LOG.info("cut %.3f s -> %.3f s (x%g, expected %.3f s)", before, after, args.factor, before / args.factor)
    args.out_words.write_text(json.dumps(scale_words(payload, args.factor, after), ensure_ascii=False, indent=1),
                              encoding="utf-8")
    LOG.info("words re-timed -> %s", args.out_words)
    if args.plan is not None:
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        args.out_plan.write_text(json.dumps(scale_plan(plan, args.factor), ensure_ascii=False, indent=1), encoding="utf-8")
        LOG.info("plan re-timed -> %s", args.out_plan)
    return 0


if __name__ == "__main__":
    sys.exit(main())
