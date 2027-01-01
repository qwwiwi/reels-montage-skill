#!/usr/bin/env python3
"""Photo and plain frames 1080x1920 with white / dark text plates that look like the Instagram editor.

Use it only to prepare a frame that copies the editor's own plain plates; anything that looks like a banner is not
this style.

Usage:
    python3 plates.py --spec frames.json --out <dir>

Spec: ``{"frames": [{"name": "1", "photo": "me.jpg", "crop_x": 0.5, "plates": [{"lines": ["..."], "y": 330,
"style": "white", "size": 64}]}, {"name": "2", "color": "#18181B", "plates": [...]}]}``. ``photo`` is relative to the
spec file; a frame without it is a plain slide of ``color``. ``crop_x`` is the horizontal centre of the 9:16 crop
(0 left, 1 right). Break lines by hand. ``y`` is the top of the plate in pixels.
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

LOG = logging.getLogger("plates")

W, H = 1080, 1920
MAX_LINE_W = 1000
SAFE_TOP, SAFE_BOTTOM = int(0.14 * H), int(0.84 * H)  # the app's interface covers the rest
STYLES = {"white": ((255, 255, 255), (12, 12, 14)), "dark": ((20, 20, 22), (255, 255, 255))}  # plate, text
_DEB = "/usr/share/fonts/truetype"
FONT_CANDIDATES: tuple[Path, ...] = (
    Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),  # macOS
    Path(f"{_DEB}/dejavu/DejaVuSans-Bold.ttf"),
    Path(f"{_DEB}/liberation/LiberationSans-Bold.ttf"),
    Path(f"{_DEB}/noto/NotoSans-Bold.ttf"),
    Path("/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"),
    Path("/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf"),
)


def find_font(font: Path | None) -> Path:
    """The --font file, else the first installed bold font, else what fontconfig offers.

    Raises:
        SystemExit: no usable font.
    """
    if font is not None:
        if not font.is_file():
            raise SystemExit(f"Font not found: {font}")
        return font
    for path in FONT_CANDIDATES:
        if path.is_file():
            return path
    if shutil.which("fc-match"):
        out = subprocess.run(["fc-match", "-f", "%{file}", "sans:bold:lang=ru"], check=True, capture_output=True,
                             text=True).stdout.strip()
        if out and Path(out).is_file():
            return Path(out)
    raise SystemExit("No font found: pass --font /path/to/Font-Bold.ttf (with Cyrillic).")


def background(photo: Path, crop_x: float) -> Image.Image:
    """The photo upright (EXIF), cropped to 9:16 around ``crop_x`` and scaled to 1080x1920."""
    if photo.suffix.lower() in (".heic", ".heif"):
        try:
            from pillow_heif import register_heif_opener
        except ImportError as exc:
            raise SystemExit(f"{photo.name} is HEIC: pip install pillow-heif, or export it as JPG") from exc
        register_heif_opener()
    if not photo.is_file():
        raise SystemExit(f"Photo not found: {photo}")
    im = ImageOps.exif_transpose(Image.open(photo)).convert("RGB")
    w, h = im.size
    cw = min(w, h * W / H)
    ch = cw * H / W
    x = min(max(crop_x * w - cw / 2, 0), w - cw)
    y = (h - ch) / 2
    return im.crop((int(x), int(y), int(x + cw), int(y + ch))).resize((W, H), Image.LANCZOS)


def plate(im: Image.Image, lines: list[str], y: int, font: Path, style: str = "white",
          size: int = 64) -> Image.Image:
    """Draw centred lines on a plate with stepped rounded edges, as the editor does.

    Raises:
        SystemExit: lines are not a list of strings, unknown style or a line wider than the frame.
    """
    if not isinstance(lines, list) or not all(isinstance(text, str) for text in lines):
        raise SystemExit(f'Plate lines must be a list of strings, like ["first", "second"]: {lines!r}')
    if style not in STYLES:
        raise SystemExit(f"Unknown plate style {style!r} (white or dark)")
    fill, ink = STYLES[style]
    face = ImageFont.truetype(str(font), size)
    line_h, pad = int(size * 1.42), int(size * 0.42)
    mask = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(mask)
    for i, text in enumerate(lines):
        width = draw.textlength(text, font=face)
        if width + 2 * pad > MAX_LINE_W:
            raise SystemExit(f"Line is too wide, break it: {text!r}")
        draw.rounded_rectangle((W / 2 - width / 2 - pad, y + i * line_h - (2 if i else 0),
                                W / 2 + width / 2 + pad, y + (i + 1) * line_h), 18, fill=255)
    if y < SAFE_TOP or y + len(lines) * line_h > SAFE_BOTTOM:
        LOG.warning("plate %r is under the app interface (keep y within %d-%d)", lines, SAFE_TOP, SAFE_BOTTOM)
    out = im.convert("RGB")
    out.paste(Image.new("RGB", (W, H), fill), (0, 0), mask)
    text_draw = ImageDraw.Draw(out)
    for i, text in enumerate(lines):
        text_draw.text((W / 2, y + i * line_h + line_h / 2), text, font=face, fill=ink, anchor="mm")
    return out


def _file_key(path: Path) -> str:
    """One key per file on a case-insensitive disk (macOS): resolved, NFC, case folded."""
    return unicodedata.normalize("NFC", str(path.resolve())).casefold()


def frame_paths(frames: list[dict], spec_dir: Path, out: Path) -> list[Path]:
    """``<out>/<name>.jpg`` of every frame, all checked before anything is written.

    Raises:
        SystemExit: a name that is not a plain file name, a link in the output folder, a source photo or another
            frame under the same file.
    """
    photos = [spec_dir / frame["photo"] for frame in frames if "photo" in frame]
    photo_keys = {_file_key(photo) for photo in photos}
    taken: set[str] = set()
    paths: list[Path] = []
    for number, frame in enumerate(frames, start=1):
        name = frame["name"]
        text = str(name) if isinstance(name, (str, int)) and not isinstance(name, bool) else ""
        if not text or text.startswith(".") or any(c in text for c in "/\\\0"):
            raise SystemExit(f"Кадр {number}: name – это имя файла без папок и без точки в начале, а не {name!r}")
        path = out / f"{text}.jpg"
        if path.is_symlink():
            raise SystemExit(f"Кадр {number}: {path} – это ссылка, запись по ней запрещена")
        key = _file_key(path)
        if key in photo_keys or any(path.exists() and p.exists() and path.samefile(p) for p in photos):
            raise SystemExit(f"Кадр {number}: {path} перезапишет исходное фото – смените name или --out")
        if key in taken:
            raise SystemExit(f"Кадр {number}: два кадра с одинаковым name {text!r}")
        taken.add(key)
        paths.append(path)
    return paths


def main(argv: list[str] | None = None) -> int:
    """Render every frame of the spec to ``<out>/<name>.jpg``."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--spec", type=Path, required=True, help="JSON with the frames (examples/frames.json)")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--font", type=Path, default=None, help="bold .ttf/.ttc with Cyrillic")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    font = find_font(args.font)
    try:
        frames = json.loads(args.spec.read_text(encoding="utf-8"))["frames"]
        paths = frame_paths(frames, args.spec.parent, args.out)
        args.out.mkdir(parents=True, exist_ok=True)
        for frame, path in zip(frames, paths):
            if "photo" in frame:
                im = background(args.spec.parent / frame["photo"], float(frame.get("crop_x", 0.5)))
            else:
                im = Image.new("RGB", (W, H), frame.get("color", "#18181B"))
            for item in frame.get("plates", []):
                im = plate(im, item["lines"], int(item["y"]), font, item.get("style", "white"),
                           int(item.get("size", 64)))
            im.save(path, quality=95)
            LOG.info("frame -> %s", path)
    except (KeyError, ValueError, TypeError) as exc:
        raise SystemExit(f"{args.spec}: bad spec ({type(exc).__name__}: {exc})") from exc
    return 0


if __name__ == "__main__":
    sys.exit(main())
