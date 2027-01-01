#!/usr/bin/env python3
"""Minimal montage for vertical talking-head reels and stories.

Pipeline: word-level transcript (local faster-whisper, Groq Whisper or a ready JSON) -> trim the
start so the video opens on the first word -> light header above the head (title + optional logo
row) -> minimal captions (white, soft shadow, no box, no stroke) -> 1080x1920 H.264 mp4 with the
original audio.

Captions and header are transparent PNGs drawn with Pillow and burned in with the ffmpeg overlay
filter. Needs ffmpeg/ffprobe, Pillow and a TrueType font with Cyrillic (found on macOS and Linux,
or passed with --font). Optional: faster-whisper, opencv-python.
"""

from __future__ import annotations

import argparse
import json
import logging
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import uuid
import wave
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PIL import Image as PILImage
    from PIL import ImageFont as PILFont

log = logging.getLogger("montage")

W, H = 1080, 1920
TRACKING = -0.025  # tight tracking, fraction of font size
WHITE = (255, 255, 255, 245)
DEFAULT_HEAD_TOP = 514  # px in the 1080x1920 frame, a selfie held at arm's length
HEADER_GAP = 24  # px between the header bottom and the head top
HEADER_MIN_Y = 160  # do not climb into the stories/reels top UI
CAPTION_CENTER_Y = 1478  # lower third
CAPTION_SIZE = 56
TITLE_SIZE = 44
LABEL_SIZE = 36
LOGO_PX = 64  # longer side of a logo in the row
TEXT_MAX_W = 1000  # wrap a line only when it would not fit the frame
TRIM_PAD = 0.25  # seconds kept before the first word
LOCAL_MODEL = "large-v3-turbo"
GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
GROQ_MODEL = "whisper-large-v3"

_MAC = "/System/Library/Fonts"
_DEB = "/usr/share/fonts/truetype"
# (bold file, face index, medium file, face index), tried in this order: macOS, then common Linux packages.
FONT_CANDIDATES: tuple[tuple[Path, int, Path, int], ...] = (
    (Path(f"{_MAC}/HelveticaNeue.ttc"), 1, Path(f"{_MAC}/HelveticaNeue.ttc"), 10),
    (Path(f"{_MAC}/Supplemental/Arial Bold.ttf"), 0, Path(f"{_MAC}/Supplemental/Arial.ttf"), 0),
    (Path(f"{_DEB}/dejavu/DejaVuSans-Bold.ttf"), 0, Path(f"{_DEB}/dejavu/DejaVuSans.ttf"), 0),
    (Path(f"{_DEB}/liberation/LiberationSans-Bold.ttf"), 0, Path(f"{_DEB}/liberation/LiberationSans-Regular.ttf"), 0),
    (Path(f"{_DEB}/noto/NotoSans-Bold.ttf"), 0, Path(f"{_DEB}/noto/NotoSans-Medium.ttf"), 0),
    (Path("/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"), 0, Path("/usr/share/fonts/TTF/DejaVuSans.ttf"), 0),
    (Path("/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf"), 0,
     Path("/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf"), 0),
)


@dataclass(frozen=True)
class Face:
    """One font face: file and index inside a TTC."""

    path: Path
    index: int = 0


@dataclass(frozen=True)
class Fonts:
    """Bold face for the title and captions, medium face for logo labels."""

    bold: Face
    medium: Face


@dataclass
class Word:
    """One transcript word with timing in seconds."""

    text: str
    start: float
    end: float


@dataclass
class Overlay:
    """A PNG burned into the video at a fixed y between start and end (None = whole video)."""

    png: Path
    y: int
    start: float | None = None
    end: float | None = None


# ---------------------------------------------------------------- helpers


def run(cmd: list[str]) -> str:
    """Run a command and return stdout; on failure exit with what the command said."""
    log.debug("run: %s", " ".join(cmd))
    res = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    if res.returncode != 0:
        raise SystemExit(f"{cmd[0]} failed: {res.stderr.strip()[-800:]}")
    return res.stdout


def probe_duration(path: Path) -> float:
    """Return media duration in seconds via ffprobe."""
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)])
    return float(out.strip())


def warn_if_hdr(video: Path) -> None:
    """HDR (the iPhone default) is not tone-mapped here, colours may look wrong after upload."""
    transfer = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=color_transfer",
                    "-of", "csv=p=0", str(video)]).strip().rstrip(",")
    if transfer in ("arib-std-b67", "smpte2084"):
        log.warning("the input is HDR and is not converted to SDR: check the colours, or record with HDR video off")


def fit_filter() -> str:
    """ffmpeg filter that scales and centre-crops any source to 1080x1920."""
    return f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1"


def fontconfig_match(style: str) -> Path | None:
    """Ask fontconfig (Linux) for a Russian-capable sans font; None without fontconfig."""
    if not shutil.which("fc-match"):
        return None
    out = run(["fc-match", "-f", "%{file}", f"sans:{style}:lang=ru"]).strip()
    return Path(out) if out else None


def find_fonts(font: Path | None, font_medium: Path | None,
               candidates: tuple[tuple[Path, int, Path, int], ...] = FONT_CANDIDATES,
               fc_match: Callable[[str], Path | None] = fontconfig_match) -> Fonts:
    """Pick the fonts: --font, else the first installed candidate, else fontconfig.

    ``--font-medium`` replaces the medium face in every case, with or without ``--font``.

    Raises:
        SystemExit: no usable font, or a given file does not exist.
    """
    for path in (font, font_medium):
        if path is not None and not path.is_file():
            raise SystemExit(f"Font not found: {path}")
    if font is not None:
        return Fonts(Face(font), Face(font_medium or font))
    fonts = _system_fonts(candidates, fc_match)
    return Fonts(fonts.bold, Face(font_medium)) if font_medium is not None else fonts


def _system_fonts(candidates: tuple[tuple[Path, int, Path, int], ...],
                  fc_match: Callable[[str], Path | None]) -> Fonts:
    """The first installed candidate pair, else what fontconfig offers.

    Raises:
        SystemExit: no usable font.
    """
    for bold, bold_index, medium, medium_index in candidates:
        if bold.is_file():
            face = Face(bold, bold_index)
            return Fonts(face, Face(medium, medium_index) if medium.is_file() else face)
    found = fc_match("bold")
    if found is not None and found.is_file():
        return Fonts(Face(found), Face(fc_match("medium") or found))
    raise SystemExit("No font found: pass --font /path/to/Font-Bold.ttf (with Cyrillic), "
                     "or install DejaVu (Debian/Ubuntu: apt install fonts-dejavu-core).")


def parse_logo(value: str) -> tuple[Path, str]:
    """Split a --logo value ``FILE`` or ``FILE=Label`` into (file, label)."""
    path, label = Path(value).expanduser(), ""
    if not path.is_file() and "=" in value:
        head, label = value.rsplit("=", 1)
        path = Path(head).expanduser()
    if not path.is_file():
        raise SystemExit(f"Logo not found: {path}")
    return path, label


# ---------------------------------------------------------------- transcript


def fingerprint(video: Path) -> dict[str, object]:
    """What tells one input file from another, kept in tr.json so a transcript is not reused for another video."""
    stat = video.stat()
    return {"name": video.name, "size": stat.st_size, "mtime_ns": stat.st_mtime_ns}


def transcript_matches(tr_json: Path, video: Path) -> bool:
    """True when tr_json was made from this very input file."""
    try:
        return json.loads(tr_json.read_text(encoding="utf-8")).get("source") == fingerprint(video)
    except (OSError, ValueError, AttributeError):
        return False


def save_words(out_json: Path, words: list[dict[str, object]], video: Path) -> None:
    """Write the transcript in the Whisper verbose_json shape (``words[]``)."""
    if not words:
        raise SystemExit("No words recognised: check that the video has speech (or use --captions off --trim 0).")
    payload = {"source": fingerprint(video), "words": words}
    out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    log.info("transcript saved: %s (%d words)", out_json, len(words))


def transcribe_local(video: Path, out_json: Path, model_name: str, language: str) -> None:
    """Transcribe on this computer with faster-whisper (no key; the model is downloaded once)."""
    try:
        from faster_whisper import WhisperModel  # heavy optional import
    except ImportError as exc:
        raise SystemExit("faster-whisper is not installed: pip install faster-whisper, "
                         "or pass --engine groq / --transcript words.json") from exc
    import numpy as np  # installed with faster-whisper

    # Decode with ffmpeg: faster-whisper's own decoder breaks with some PyAV versions.
    with tempfile.TemporaryDirectory() as td:
        wav = Path(td) / "audio.wav"
        run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(video), "-vn", "-ac", "1", "-ar", "16000",
             "-c:a", "pcm_s16le", str(wav)])
        with wave.open(str(wav), "rb") as fh:
            samples = np.frombuffer(fh.readframes(fh.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    segments, _info = model.transcribe(samples, language=language, word_timestamps=True)
    save_words(out_json, [{"word": w.word.strip(), "start": float(w.start), "end": float(w.end)}
                          for seg in segments for w in seg.words or [] if w.word.strip()], video)


def read_groq_key(key_file: Path | None) -> str:
    """Read the Groq key from env or a file. The value is never logged."""
    for var in ("GROQ_API_KEY", "GROQ_KEY"):
        val = os.environ.get(var, "").strip()
        if val:
            return val
    if key_file is not None and key_file.expanduser().is_file():
        return key_file.expanduser().read_text(encoding="utf-8").strip()
    raise SystemExit("Groq key not found: set GROQ_API_KEY or pass --groq-key-file.")


def multipart(fields: dict[str, str], file_field: str, file_path: Path) -> tuple[bytes, str]:
    """Build a multipart/form-data body for one file plus text fields."""
    boundary = uuid.uuid4().hex
    parts: list[bytes] = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        for name, value in fields.items()
    ]
    ctype = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
    parts.append(
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="{file_field}"; '
            f'filename="{file_path.name}"\r\nContent-Type: {ctype}\r\n\r\n'
        ).encode()
        + file_path.read_bytes()
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def transcribe_groq(video: Path, out_json: Path, key: str, language: str) -> None:
    """Send the audio to Groq Whisper and save word timestamps into out_json."""
    with tempfile.TemporaryDirectory() as td:
        audio = Path(td) / "audio.m4a"
        run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(video), "-vn", "-ac", "1", "-ar", "16000",
             "-c:a", "aac", "-b:a", "64k", str(audio)])
        fields = {
            "model": GROQ_MODEL,
            "response_format": "verbose_json",
            "timestamp_granularities[]": "word",
            "language": language,
        }
        body, ctype = multipart(fields, "file", audio)
    req = urllib.request.Request(GROQ_URL, data=body, method="POST")
    req.add_header("Authorization", f"Bearer {key}")
    req.add_header("Content-Type", ctype)
    req.add_header("User-Agent", "minimal-montage")  # the default Python agent is often refused
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:  # body may help, headers never echoed
        raise SystemExit(f"Groq API HTTP {exc.code}: {exc.read().decode(errors='replace')[:300]}") from exc
    save_words(out_json, data.get("words") or [], video)


def load_words(tr_json: Path) -> list[Word]:
    """Load words[] (key ``word``, or ``w`` as written by reel-montage/transcribe.py)."""
    data = json.loads(tr_json.read_text(encoding="utf-8"))
    words = [Word(str(w.get("word", w.get("w", ""))).strip(), float(w["start"]), float(w["end"]))
             for w in data.get("words", [])]
    words = [w for w in words if w.text]
    if not words:
        raise SystemExit(f"No words in {tr_json}")
    return words


def parse_fixes(pairs: list[str], fixes_file: Path | None) -> dict[str, str]:
    """Collect mis-hearing fixes: 'heard=correct' pairs and/or a JSON object file."""
    fixes: dict[str, str] = {}
    if fixes_file is not None:
        fixes.update({k.lower(): v for k, v in json.loads(fixes_file.read_text(encoding="utf-8")).items()})
    for pair in pairs:
        if "=" not in pair:
            raise SystemExit(f"--fix expects heard=correct, got: {pair}")
        heard, correct = pair.split("=", 1)
        fixes[heard.strip().lower()] = correct.strip()
    for heard in fixes:
        if len(heard.split()) != 1:
            raise SystemExit(f"A fix replaces one word at a time, got: {heard!r} (fix each word separately)")
    return fixes


def lower_keep_acronyms(text: str) -> str:
    """Lower-case letters but keep Latin acronyms like AI, MCP, API as they are."""
    return re.sub(r"[^\W\d_]+", lambda m: m.group() if re.fullmatch(r"[A-Z]{2,}", m.group()) else m.group().lower(),
                  text)


def apply_fixes(words: list[Word], fixes: dict[str, str], lower: bool) -> list[Word]:
    """Lower-case (optional) and replace known mis-hearings, keeping trailing punctuation."""
    out: list[Word] = []
    for w in words:
        text = lower_keep_acronyms(w.text) if lower else w.text
        m = re.match(r"^(.*?)([.,?!:;…]*)$", text)
        core, tail = (m.group(1), m.group(2)) if m else (text, "")
        repl = fixes.get(core.lower())
        out.append(Word(f"{repl}{tail}" if repl is not None else text, w.start, w.end))
    return out


def chunk_words(words: list[Word], max_words: int) -> list[list[Word]]:
    """Group words into short caption chunks: max_words or a sentence/clause break."""
    chunks: list[list[Word]] = []
    cur: list[Word] = []
    for w in words:
        cur.append(w)
        if len(cur) >= max_words or re.search(r"[.,?!]$", w.text):
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    return chunks


# ---------------------------------------------------------------- rendering


def load_font(face: Face, size: int) -> PILFont.FreeTypeFont:
    """Open a font face at a size."""
    from PIL import ImageFont

    return ImageFont.truetype(str(face.path), size, index=face.index)


def tracked_width(text: str, f: PILFont.FreeTypeFont, size: int) -> float:
    """Width of text drawn with manual tight tracking."""
    return sum(f.getlength(c) for c in text) + TRACKING * size * (len(text) - 1)


def soft_shadow(txt: PILImage.Image, opacity: float) -> PILImage.Image:
    """Compose txt over a blurred dark copy of its alpha (soft drop shadow, no box)."""
    from PIL import Image, ImageFilter

    out = Image.new("RGBA", txt.size, (0, 0, 0, 0))
    sh = Image.new("RGBA", txt.size, (0, 0, 0, 0))
    sh.putalpha(txt.split()[3].point(lambda v: int(v * opacity)))
    out.alpha_composite(sh.filter(ImageFilter.GaussianBlur(6)), (0, 2))
    out.alpha_composite(txt)
    return out


def text_layer(lines: list[str], size: int, face: Face, height: int, line_k: float = 1.2) -> PILImage.Image:
    """Full-width transparent layer with centred, tightly tracked white lines."""
    from PIL import Image, ImageDraw

    txt = Image.new("RGBA", (W, height), (0, 0, 0, 0))
    dr = ImageDraw.Draw(txt)
    f = load_font(face, size)
    lh = size * line_k
    y0 = height / 2 - lh * (len(lines) - 1) / 2
    for i, line in enumerate(lines):
        x = W / 2 - tracked_width(line, f, size) / 2
        for c in line:  # Pillow has no tracking, draw glyph by glyph
            dr.text((x, y0 + i * lh), c, font=f, anchor="lm", fill=WHITE)
            x += f.getlength(c) + TRACKING * size
    return soft_shadow(txt, 0.65)


def wrap(text: str, size: int, face: Face, max_w: int) -> list[str]:
    """Greedy word wrap by tracked width."""
    f = load_font(face, size)
    lines: list[str] = []
    cur = ""
    for word in text.split():
        cand = f"{cur} {word}".strip()
        if cur and tracked_width(cand, f, size) > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = cand
    return lines + [cur] if cur else lines


def png_icon(path: Path, px: int) -> PILImage.Image:
    """Load a raster logo, crop transparent margins, fit the longer side to px."""
    from PIL import Image, UnidentifiedImageError

    try:
        im = Image.open(path).convert("RGBA")
    except UnidentifiedImageError as exc:
        raise SystemExit(f"Logo must be a PNG, WEBP or JPG file (not SVG): {path}") from exc
    bbox = im.getbbox()
    if bbox:
        im = im.crop(bbox)
    k = px / max(im.size)
    return im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)


def logo_row(logos: list[tuple[Path, str]], fonts: Fonts) -> PILImage.Image:
    """Centred row of logo + label items with a soft shadow."""
    from PIL import Image, ImageDraw

    items = [(png_icon(path, LOGO_PX), label) for path, label in logos]
    lf = load_font(fonts.medium, LABEL_SIZE)
    gap_icon, gap_item, rh = 16, 64, 90
    widths = [ic.width + (gap_icon + lf.getlength(label) if label else 0) for ic, label in items]
    row_w = sum(widths) + gap_item * (len(items) - 1)
    txt = Image.new("RGBA", (W, rh), (0, 0, 0, 0))
    dr = ImageDraw.Draw(txt)
    x = (W - row_w) / 2
    for (ic, label), wd in zip(items, widths):
        txt.alpha_composite(ic, (max(0, round(x)), (rh - ic.height) // 2))
        if label:
            dr.text((x + ic.width + gap_icon, rh / 2), label, font=lf, anchor="lm", fill=WHITE)
        x += wd + gap_item
    return soft_shadow(txt, 0.55)


def header_image(title: str, logos: list[tuple[Path, str]], fonts: Fonts) -> PILImage.Image:
    """Title lines (manual \\n breaks kept, long lines wrapped) plus an optional logo row."""
    from PIL import Image

    lines: list[str] = []
    for raw in title.replace("\\n", "\n").split("\n"):
        lines.extend(wrap(raw, TITLE_SIZE, fonts.bold, TEXT_MAX_W) or [""])
    tl = text_layer(lines, TITLE_SIZE, fonts.bold, int(TITLE_SIZE * 1.12 * len(lines) + 40), 1.12)
    if not logos:
        return tl
    row = logo_row(logos, fonts)
    overlap = 14  # pull the row up into the title layer's bottom padding
    out = Image.new("RGBA", (W, tl.height + row.height - overlap), (0, 0, 0, 0))
    out.alpha_composite(tl, (0, 0))
    out.alpha_composite(row, (0, tl.height - overlap))
    return out


# ---------------------------------------------------------------- head detection


def detect_head_top(video: Path, trim: float, duration: float) -> int | None:
    """Estimate the head top (px, output frame) from OpenCV face boxes on a few frames.

    Returns the highest (smallest y) estimate, or None when OpenCV is missing or no face found.
    """
    try:
        import cv2  # optional dependency
    except ImportError:
        log.warning("opencv-python not installed: head auto-detection skipped")
        return None
    if not hasattr(cv2, "CascadeClassifier"):  # OpenCV 5 dropped it
        log.warning("this OpenCV has no face detector (install opencv-python-headless<5)")
        return None
    cascade = cv2.CascadeClassifier(str(Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"))
    tops: list[int] = []
    with tempfile.TemporaryDirectory() as td:
        span = max(duration - trim, 0.1)
        for i in range(5):
            t = trim + span * (i + 0.5) / 5
            frame = Path(td) / f"f{i}.png"
            run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{t:.2f}", "-i", str(video),
                 "-frames:v", "1", "-vf", fit_filter(), str(frame)])
            img = cv2.imread(str(frame), cv2.IMREAD_GRAYSCALE)
            if img is None:
                continue
            faces = cascade.detectMultiScale(img, scaleFactor=1.1, minNeighbors=5, minSize=(200, 200))
            if len(faces):
                _x, y, _w, h = max(faces, key=lambda b: b[2] * b[3])
                tops.append(int(y - 0.35 * h))  # the Haar box starts near the brows; add hair
    if not tops:
        log.warning("no face found on sampled frames")
        return None
    return max(0, min(tops))


# ---------------------------------------------------------------- main


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """CLI definition."""
    p = argparse.ArgumentParser(
        description="Minimal montage for vertical reels and stories: start on the first word, "
        "light header above the head, minimal captions, original audio, 1080x1920 mp4.",
    )
    p.add_argument("--input", required=True, type=Path, help="raw vertical talking-head video (.mov/.mp4)")
    p.add_argument("--out", required=True, type=Path, help="output .mp4")
    p.add_argument("--title", default="", help=r"header text; use \n for manual line breaks; empty = no header")
    p.add_argument("--logo", action="append", default=[], metavar="FILE[=LABEL]",
                   help="logo under the title: a PNG/WEBP file and an optional label (repeatable)")
    p.add_argument("--font", type=Path, default=None, help="bold .ttf/.ttc with Cyrillic (default: system font)")
    p.add_argument("--font-medium", type=Path, default=None, help="font of the logo labels (default: --font)")
    p.add_argument("--head-top-px", default="auto",
                   help=f"y of the head top in the 1080x1920 frame, or auto (OpenCV, fallback {DEFAULT_HEAD_TOP})")
    p.add_argument("--trim", default="auto",
                   help=f"start cut in seconds, or auto = first word start - {TRIM_PAD}s")
    p.add_argument("--captions", choices=["on", "off"], default="on")
    p.add_argument("--caption-weight", choices=["bold", "medium"], default="bold")
    p.add_argument("--caption-case", choices=["lower", "keep"], default="lower",
                   help="lower-case captions (Latin acronyms like AI stay), or keep the recogniser casing")
    p.add_argument("--max-words", type=int, default=3, help="max words per caption chunk")
    p.add_argument("--transcript", default="auto",
                   help="JSON with words[] (word/start/end), or auto = transcribe with --engine")
    p.add_argument("--engine", choices=["local", "groq"], default="local",
                   help="local = faster-whisper on this computer; groq = send the audio to Groq (needs a key)")
    p.add_argument("--model", default=LOCAL_MODEL, help="faster-whisper model of the local engine")
    p.add_argument("--language", default="ru", help="speech language")
    p.add_argument("--groq-key-file", type=Path, default=None,
                   help="file with the Groq key (used if GROQ_API_KEY/GROQ_KEY env is empty)")
    p.add_argument("--fix", action="append", default=[], metavar="HEARD=CORRECT",
                   help="replace a mis-heard word, e.g. 'клод=Claude' (repeatable)")
    p.add_argument("--fixes-file", type=Path, default=None, help='JSON {"heard": "correct"} of fixes')
    p.add_argument("--workdir", type=Path, default=None,
                   help="where tr.json, PNG overlays and review frames go (default: <out>_work)")
    p.add_argument("--review-frames", type=int, default=4, help="frames to export for review (0 = none)")
    p.add_argument("--crf", type=int, default=21)
    p.add_argument("-v", "--verbose", action="store_true")
    return p.parse_args(argv)


def resolve_trim(arg: str, words: list[Word] | None) -> float:
    """auto -> first word start minus TRIM_PAD (never below 0); otherwise a number."""
    if arg != "auto":
        return max(0.0, float(arg))
    if not words:
        log.warning("--trim auto without a transcript: no trim")
        return 0.0
    return max(0.0, round(words[0].start - TRIM_PAD, 2))


def build_overlays(args: argparse.Namespace, fonts: Fonts, words: list[Word] | None, trim: float,
                   duration: float, work: Path) -> list[Overlay]:
    """Render caption and header PNGs and return their placement."""
    overlays: list[Overlay] = []
    if args.captions == "on" and words:
        fixes = parse_fixes(args.fix, args.fixes_file)
        fixed = apply_fixes(words, fixes, lower=args.caption_case == "lower")
        shifted = [Word(w.text, w.start - trim, w.end - trim) for w in fixed if w.end > trim]
        chunks = chunk_words(shifted, args.max_words)
        face = fonts.bold if args.caption_weight == "bold" else fonts.medium
        cap_h = 170  # room for two lines
        for i, c in enumerate(chunks):
            png = work / f"cap{i:03d}.png"
            lines = wrap(" ".join(w.text for w in c), CAPTION_SIZE, face, TEXT_MAX_W)
            text_layer(lines, CAPTION_SIZE, face, cap_h).save(png)
            nxt = chunks[i + 1][0].start if i + 1 < len(chunks) else c[-1].end + 0.4
            overlays.append(Overlay(png, CAPTION_CENTER_Y - cap_h // 2, max(0.0, c[0].start),
                                    min(nxt, c[-1].end + 0.6)))
        log.info("captions: %d chunks", len(chunks))
    if args.title.strip():
        hd = header_image(args.title, [parse_logo(v) for v in args.logo], fonts)
        png = work / "header.png"
        hd.save(png)
        if args.head_top_px == "auto":
            head_top = detect_head_top(args.input, trim, duration)
            if head_top is None:
                head_top = DEFAULT_HEAD_TOP
                log.warning("head top fallback %d px - check the review frames", head_top)
        else:
            head_top = int(args.head_top_px)
        y = head_top - HEADER_GAP - hd.height
        if y < HEADER_MIN_Y:  # the title never goes on the face: stop before the render
            raise SystemExit(f"Заголовок не помещается над головой – уменьшите блок на {HEADER_MIN_Y - y} пикс.: "
                             f"сократите текст или уберите --logo. Сейчас блок {hd.height} пикс., макушка на "
                             f"y={head_top}; если она найдена неверно, задайте --head-top-px")
        log.info("header %dx%d at y=%d (head top %d)", hd.width, hd.height, y, head_top)
        overlays.append(Overlay(png, y))  # whole duration
    return overlays


def render(src: Path, out: Path, trim: float, overlays: list[Overlay], crf: int) -> None:
    """Trim, fit to 1080x1920, burn overlays, keep the original audio."""
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{trim:.3f}", "-i", str(src)]
    for ov in overlays:
        cmd += ["-i", str(ov.png)]
    graph = [f"[0:v]{fit_filter()}[b0]"]
    last = "b0"
    for i, ov in enumerate(overlays, start=1):
        enable = "" if ov.start is None else f":enable='gte(t,{ov.start:.2f})*lt(t,{ov.end:.2f})'"
        graph.append(f"[{last}][{i}:v]overlay=0:{ov.y}{enable}[o{i}]")
        last = f"o{i}"
    cmd += ["-filter_complex", ";".join(graph), "-map", f"[{last}]", "-map", "0:a:0?",
            "-c:v", "libx264", "-crf", str(crf), "-preset", "medium", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out)]
    run(cmd)


def export_review_frames(out: Path, work: Path, n: int) -> list[Path]:
    """Save n evenly spaced frames (first at 0.1 s) for a visual check before posting."""
    if n <= 0:
        return []
    dur = probe_duration(out)
    frames: list[Path] = []
    for i in range(n):
        t = 0.1 if i == 0 else dur * i / n
        fp = work / f"review_{i:02d}_{t:05.1f}s.jpg"
        run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{t:.2f}", "-i", str(out),
             "-frames:v", "1", "-q:v", "3", str(fp)])
        frames.append(fp)
    return frames


def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    args = parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s %(message)s")
    if not args.input.is_file():
        raise SystemExit(f"Input not found: {args.input}")
    fonts = find_fonts(args.font, args.font_medium)
    for value in args.logo:  # fail before a long transcription
        parse_logo(value)
    parse_fixes(args.fix, args.fixes_file)
    warn_if_hdr(args.input)
    work = args.workdir or args.out.with_name(f"{args.out.stem}_work")
    work.mkdir(parents=True, exist_ok=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)

    words: list[Word] | None = None
    if args.captions == "on" or args.trim == "auto":
        if args.transcript != "auto":
            tr = Path(args.transcript)
        else:
            tr = work / "tr.json"
            if tr.is_file() and transcript_matches(tr, args.input):
                log.info("reusing %s", tr)
            elif args.engine == "groq":
                transcribe_groq(args.input, tr, read_groq_key(args.groq_key_file), args.language)
            else:
                transcribe_local(args.input, tr, args.model, args.language)
        words = load_words(tr)

    duration = probe_duration(args.input)
    trim = resolve_trim(args.trim, words)
    log.info("trim start: %.2f s", trim)
    overlays = build_overlays(args, fonts, words, trim, duration, work)
    render(args.input, args.out, trim, overlays, args.crf)
    frames = export_review_frames(args.out, work, args.review_frames)
    log.info("done: %s (%.1f s); review frames: %s", args.out, probe_duration(args.out),
             ", ".join(str(f) for f in frames) or "none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
