"""Kind of every frame of a reel: split (graphics on top, face below), full face, or graphics only.

The static hook (``hook_card_drafts.py``) stays over the opening split only, so it needs to know where that split ends.
The kind is read from the luminance of two strips of a 1080x1920 frame (top 100 px, bottom 300 px).
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

WINDOW_SECONDS = 4.0  # longer than any static hook


def strip_luma(src: Path, start: float, crop: str) -> list[float]:
    """Mean luma (YAVG) of a strip for every frame of the window.

    Args:
        src: the rendered reel.
        start: window start, seconds.
        crop: ffmpeg crop spec of the strip.

    Returns:
        One YAVG value per frame.
    """
    out = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{WINDOW_SECONDS:.3f}", "-i", str(src),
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
