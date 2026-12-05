"""Drafts of the static hook for finished ad reels (owner 02.12.2026).

For each finished reel (1080x1920, captions burned, no speed-up) the script makes
``hook-draft-N.mp4`` (first 4 s at x1.4 with the hook static the whole time) and
``hook-draft-N.png`` (frame at 0.5 s of that clip).

The finished reels mix three kinds of frames: split (graphics on top, the face in the bottom half,
y 962-1920), full face (captions burned at y ~245-475) and graphics only. The video under the hook
must fill the whole frame and show no burned caption, so the draft takes a window with no
graphics-only frame and crops every frame to a 9:16 face window scaled x2: the bottom half of a
split frame, or a lower window of a full-face frame (below the caption band). The kind of each frame
is read from the luminance of two strips (top 100 px, bottom 300 px).

Usage:
    python3 hook_drafts.py --input <dir with reklama-rolik-N.mp4> --out <dir> [--reels 1 2 3]
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

LOG = logging.getLogger("hook_drafts")
HERE = Path(__file__).resolve().parent

SPEED = 1.4
OUT_SECONDS = 4.0
SRC_SECONDS = OUT_SECONDS * SPEED  # 5.6 s of the finished reel
FPS = 30
ACCENT = "#E0714F"  # coral, as in the owner's reference

# 9:16 face window, scaled x2 to 1080x1920
CROP_W, CROP_H, CROP_X = 538, 956, 271
SPLIT_Y = 963  # bottom half of a split frame (the seam line is at y ~958-961)
FULL_Y = 500  # full-face frame: below the burned caption band (y ~245-475, two lines)


@dataclass(frozen=True)
class Draft:
    """One hook draft: texts and the window of the finished reel (seconds)."""

    reel: int
    tool: str
    lines: tuple[str, ...]
    start: float


# Variant A texts (brief). Windows: the earliest 5.6 s with the face on screen the whole time
# (no graphics-only frame); a start is shifted when the 0.5 s frame caught a blink.
DRAFTS: tuple[Draft, ...] = (
    Draft(1, "Claude и Codex", ("Лучшие агенты", "[2027]"), 9.4),
    Draft(2, "Claude и Codex", ("Освоить", "[за выходные]"), 0.0),
    Draft(3, "Claude", ("Дай [первую]", "[задачу]"), 29.4),
    Draft(4, "Codex", ("Агент", "[за выходные]"), 14.8),
    Draft(5, "AI-агенты", ("В вашем", "[бизнесе]"), 0.0),
)


def strip_luma(src: Path, start: float, crop: str) -> list[float]:
    """Mean luma (YAVG) of a strip for every frame of the window.

    Args:
        src: finished reel.
        start: window start, seconds.
        crop: ffmpeg crop spec of the strip.

    Returns:
        One YAVG value per frame.
    """
    out = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{SRC_SECONDS:.3f}", "-i", str(src),
         "-vf", f"crop={crop},signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-",
         "-an", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    ).stdout
    return [float(v) for v in re.findall(r"YAVG=([\d.]+)", out)]


def frame_kinds(src: Path, start: float) -> str:
    """Kind of every frame in the window: S split, F full face, G graphics only."""
    top = strip_luma(src, start, "1080:100:0:0")
    bottom = strip_luma(src, start, "1080:300:0:1600")
    return "".join("G" if b < 40 else ("S" if t < 40 else "F") for t, b in zip(top, bottom))


def runs(kinds: str, kind: str) -> list[tuple[int, int]]:
    """Inclusive frame ranges where ``kinds`` equals ``kind``."""
    return [(m.start(), m.end() - 1) for m in re.finditer(f"{kind}+", kinds)]


def crop_filter(kinds: str) -> str:
    """Crop with a per-frame y: the split bottom half, or the lower window of a full-face frame."""
    full = runs(kinds, "F")
    if not full:
        y = str(SPLIT_Y)
    else:
        cond = "+".join(f"between(n,{a},{b})" for a, b in full)
        y = f"'if({cond},{FULL_Y},{SPLIT_Y})'"
    return f"crop={CROP_W}:{CROP_H}:{CROP_X}:{y},scale=1080:1920:flags=lanczos,unsharp=5:5:0.5,setsar=1"


def render_plate(draft: Draft, work: Path) -> Path:
    """Render the hook plates to a transparent PNG and check their boxes."""
    spec = {"tool": draft.tool, "lines": list(draft.lines), "accent": ACCENT,
            "top": 272, "toolSize": 100, "claimSize": 92}
    spec_path = work / f"hook-{draft.reel}.json"
    spec_path.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    png = work / f"hook-plate-{draft.reel}.png"
    out = subprocess.run(["node", str(HERE / "hook_plate.mjs"), str(spec_path), str(png)],
                         capture_output=True, text=True, check=True).stdout
    boxes = json.loads(out.strip().splitlines()[-1])
    LOG.info("reel %d plates %s", draft.reel, boxes)
    bottom = boxes["claim"]["y"] + boxes["claim"]["h"]
    if boxes["tool"]["y"] < 0.14 * 1920 or bottom > 0.80 * 1920:
        raise SystemExit(f"reel {draft.reel}: plates outside the safe zone: {boxes}")
    if boxes["claimLines"] != len(draft.lines):
        raise SystemExit(f"reel {draft.reel}: claim wrapped into {boxes['claimLines']} lines")
    return png


def make_draft(draft: Draft, src: Path, out_dir: Path, work: Path) -> None:
    """Build hook-draft-N.mp4 (4 s at x1.4) and hook-draft-N.png (0.5 s)."""
    kinds = frame_kinds(src, draft.start)
    LOG.info("reel %d window %.1f-%.1f s kinds %s", draft.reel, draft.start,
             draft.start + SRC_SECONDS, kinds)
    if "G" in kinds:
        raise SystemExit(f"reel {draft.reel}: graphics-only frames in the window, pick another start")
    plate = render_plate(draft, work)
    mp4 = out_dir / f"hook-draft-{draft.reel}.mp4"
    graph = (f"[0:v]{crop_filter(kinds)}[face];[face][1:v]overlay=0:0,format=yuv420p,"
             f"setpts=PTS/{SPEED}[v];[0:a]atempo={SPEED}[a]")
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-ss", f"{draft.start:.3f}", "-t", f"{SRC_SECONDS:.3f}",
         "-i", str(src), "-loop", "1", "-i", str(plate), "-filter_complex", graph,
         "-map", "[v]", "-map", "[a]", "-t", f"{OUT_SECONDS:.3f}", "-r", str(FPS),
         "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-c:a", "aac", "-b:a", "192k",
         "-movflags", "+faststart", str(mp4)],
        check=True,
    )
    png = out_dir / f"hook-draft-{draft.reel}.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "0.5", "-i", str(mp4), "-frames:v", "1",
                    str(png)], check=True)
    LOG.info("reel %d -> %s, %s", draft.reel, mp4.name, png.name)


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--reels", type=int, nargs="*", default=[d.reel for d in DRAFTS])
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    args.out.mkdir(parents=True, exist_ok=True)
    work = args.out / "work"
    work.mkdir(exist_ok=True)
    for draft in DRAFTS:
        if draft.reel in args.reels:
            make_draft(draft, args.input / f"reklama-rolik-{draft.reel}.mp4", args.out, work)


if __name__ == "__main__":
    main()
