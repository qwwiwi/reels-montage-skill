"""Static hook card: logo, big headline and 2-4 points over the opening split of a reel.

The input is the reel rendered by ``reel.py``: it is built on the cut that ``speed_first.py`` has already sped up, so
drafts and final share one timeline. Nothing is sped up here and no time is re-calculated.

Every reel opens with a split scene: the hook card on the dark grid (top half, y 0..960) and the face in the bottom
half. The cards are described in a JSON file (``--cards``, see ``examples/hook-cards.example.json``). For each card the
script:

1. takes one frame where the top half is clean (``base``) and, if needed, paints over leftovers (a pointer) with the same
   pixels from a frame where that spot is clean (``patches``);
2. composes the still top half in headless Chrome (``hook_card_layer.mjs``): a clean grid repeated from the frame's empty
   rows and over it the headline card, the numbered points and the bottom bar, right under the 14 % safe zone;
3. lays this still top half over the reel from 0 s until the split scene ends (at most ``MAX_HOOK`` = 3 s), so the face
   of the bottom half talks under it; after that the reel goes on as is;
4. writes ``hook-draft-N.mp4`` (the first 4 s of the reel) and ``hook-draft-N.png`` (the frame at ``still``).

Final render (``--final``): the same hook over the whole reel, then loudness (-14 LUFS / -1 dBTP, two ``loudnorm``
passes). The output is ``<video name>-final.mp4``. Times in the file (``base``, ``still``, patch ``t``) are seconds of
the input video in both modes.

JSON: ``{"cards": [{"reel": 1, "video": "reel.mp4", "base": 0.5, "still": 0.5, "hook": {"title": ..., "logos":
["claude"], "points": [...], "bar": ..., "chip": ...}}]}``. ``video`` is relative to ``--input``; a logo is ``claude``,
``codex`` or a PNG / SVG / WEBP path relative to the JSON file. Advanced keys follow the dataclasses below:
``patches``, ``panels``, ``pieces``, ``logos``, ``overlay``, ``headline``, ``phase``, ``note``.

Usage (from the skill folder):
    .venv/bin/python scripts/hook_card_drafts.py --cards cards.json --input out --out out/hooks [--reels 1 2] [--final]
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import subprocess
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import TypeVar

from split_frames import frame_kinds

LOG = logging.getLogger("hook_card_drafts")

OUT_SECONDS = 4.0  # length of a draft
FPS = 30
W, TOP_H = 1080, 960  # the split scene: graphics on top of y 960, face below
GRID_TILE = 108  # rows 0..108 of the top half are the empty grid (cell 54 px), two cells high
GRID_CELL = 54
SAFE_TOP = int(0.14 * 1920)  # 268
CARD_TOP = 141  # top of the paper cards in the split scene
SHIFT = 135  # the cards move from y 141 to 276, right under the safe zone (v3: 162, a dark strip above)
KEEP_SEAM = 948  # rows from here down stay as in the frame (the seam line of the split)
MAX_HOOK = 3.0  # seconds the static hook stays, drafts and final alike
HEX_COLOUR = re.compile(r"#[0-9A-Fa-f]{6}")  # a panel colour goes into the page, nothing else is accepted
PAPER = "#FDFBF7"  # the paper of the cards in the split scene
SCRIPTS = Path(__file__).resolve().parent
LOGOS = SCRIPTS.parent / "assets" / "brand-logos"
CLAUDE = LOGOS / "claude-symbol.svg"  # Claude symbol, #D97757
CODEX = LOGOS / "codex.png"  # Codex app icon, blue-violet gradient; the cloud fills ~75 % of the file


@dataclass(frozen=True)
class Patch:
    """Rectangle (in the top half) copied from the frame at ``t`` over the base frame."""

    x: int
    y: int
    w: int
    h: int
    t: float


@dataclass(frozen=True)
class Piece:
    """Crop (x, y, w, h) of the patched frame painted at (to_x, to_y) of the layer."""

    x: int
    y: int
    w: int
    h: int
    to_x: int
    to_y: int


@dataclass(frozen=True)
class Logo:
    """Brand file drawn into the box (x, y, size) of the layer; ``erase`` paints the paper over a mono glyph first.

    ``multiply`` (logos on paper only) blends the file with the card: the white plate of the Codex app icon becomes
    the card's paper, the brand colours stay.
    """

    file: Path
    x: int
    y: int
    size: int
    erase: tuple[int, int, int, int] | None = None
    multiply: bool = False


@dataclass(frozen=True)
class Headline:
    """Paper card with a logo and one line of text (layer coordinates)."""

    text: str
    logo: Path
    x: int = 60
    y: int = CARD_TOP + SHIFT
    w: int = 960
    h: int = 150
    logo_size: int = 96
    font: int = 84


@dataclass(frozen=True)
class Hook:
    """Hook drawn in Chrome: headline card, numbered points, bottom bar (layer coordinates).

    ``logos`` go before the headline and before the bar name; ``chip`` is the lime label on the right of the bar.
    The points are centred in ``ROWS_SPAN`` (centres 492 / 591 / 690 for three points, as in the example).
    """

    title: str
    logos: tuple[Path, ...]
    points: tuple[str, ...]
    bar: str
    chip: str


HOOK_TITLE = (60, CARD_TOP + SHIFT, 960, 150)  # x, y, w, h of the headline card (example: y 276-426)
ROWS_SPAN = (452, 730)  # top of the first circle to the bottom of the last circle in the example
ROW_PITCH = 99
CIRCLE = 80
BAR = (60, 774, 960, 150)  # the bottom bar of the example


def hook_items(hook: Hook) -> list[dict[str, object]]:
    """Paint items of a ``Hook``: the headline card, one row per point, the bar."""
    x, y, w, h = HOOK_TITLE
    logos = [str(f) for f in hook.logos]
    items: list[dict[str, object]] = [{"kind": "card", "x": x, "y": y, "w": w, "h": h, "text": hook.title,
                                       "logos": logos, "logoSize": 96, "font": 84}]
    n = len(hook.points)
    top, bottom = ROWS_SPAN  # three points: the example's rows (centres 492 / 591 / 690)
    pitch = ROW_PITCH
    if n != 3:  # other counts: spread evenly between the headline card and the bar (no wide gap, no overlap)
        top, bottom = y + h, BAR[1]
        pitch = CIRCLE + (bottom - top - n * CIRCLE) / (n + 1)
    first = (top + bottom) / 2 - pitch * (n - 1) / 2
    for i, text in enumerate(hook.points):
        items.append({"kind": "row", "cx": 142, "cy": round(first + i * pitch), "d": CIRCLE, "n": i + 1,
                      "x": 212, "text": text, "font": 50})
    bx, by, bw, bh = BAR
    items.append({"kind": "bar", "x": bx, "y": by, "w": bw, "h": bh, "logos": logos, "logoSize": 52,
                  "name": hook.bar, "chip": hook.chip, "font": 44})
    return items


@dataclass(frozen=True)
class Card:
    """One reel: its video, the clean frame, the patches that clean it and the layout of the still.

    ``panels`` (x, y, w, h, colour) are flat fills painted on the grid first (where the reel covers the grid);
    ``pieces`` are painted next, in order; ``phase`` is the grid phase, every piece moves by
    ``phase`` (mod 54).
    ``overlay`` pieces are painted after the logo erasers (a word moved to make room for its logo).
    ``still`` is the second of the draft taken for the PNG.
    """

    reel: int
    base: float
    patches: tuple[Patch, ...] = field(default=())
    note: str = ""
    panels: tuple[tuple[int, int, int, int, str], ...] = field(default=())
    pieces: tuple[Piece, ...] = field(default=())
    logos: tuple[Logo, ...] = field(default=())
    overlay: tuple[Piece, ...] = field(default=())
    headline: Headline | None = None
    phase: int = SHIFT
    still: float = 0.5
    hook: Hook | None = None
    video: str = ""  # file name of the reel, relative to --input


SHIPPED_LOGOS = {"claude": CLAUDE, "codex": CODEX}
_SCALARS: dict[str, tuple[type, ...]] = {"int": (int,), "float": (int, float), "str": (str,), "bool": (bool,)}
_T = TypeVar("_T")


def _object(cls: type[_T], data: object, where: str, **nested: Callable[[object, str], object]) -> _T:
    """Build a dataclass from a JSON object; ``nested`` converts the keys that are not plain values.

    Raises:
        SystemExit: not an object, an unknown or missing key, a value of the wrong type.
    """
    if not isinstance(data, dict):
        raise SystemExit(f"{where}: expected an object")
    kinds = {f.name: str(f.type) for f in fields(cls)}
    unknown = sorted(set(data) - set(kinds))
    if unknown:
        raise SystemExit(f"{where}: unknown key {', '.join(unknown)}")
    values: dict[str, object] = {}
    for key, value in data.items():
        if key in nested:
            values[key] = nested[key](value, f"{where}.{key}")
            continue
        allowed = _SCALARS.get(kinds[key])
        if allowed and (not isinstance(value, allowed) or (isinstance(value, bool) and bool not in allowed)):
            raise SystemExit(f"{where}.{key}: expected {kinds[key]}, got {value!r}")
        values[key] = value
    try:
        return cls(**values)
    except TypeError as exc:  # a required key is missing
        raise SystemExit(f"{where}: {exc}") from exc


def _list(value: object, where: str, item: Callable[[object, str], object]) -> tuple:
    if not isinstance(value, list):
        raise SystemExit(f"{where}: expected a list")
    return tuple(item(v, f"{where}[{i}]") for i, v in enumerate(value))


def _text(value: object, where: str) -> str:
    if not isinstance(value, str) or not value:
        raise SystemExit(f"{where}: expected a non-empty string")
    return value


def _number(value: object, where: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise SystemExit(f"{where}: expected a whole number, got {value!r}")
    return value


def _panel(value: object, where: str) -> tuple[int, int, int, int, str]:
    if not isinstance(value, list) or len(value) != 5:
        raise SystemExit(f"{where}: expected [x, y, w, h, colour]")
    x, y, w, h = (_number(v, where) for v in value[:4])
    colour = value[4]
    if not isinstance(colour, str) or not HEX_COLOUR.fullmatch(colour):
        raise SystemExit(f"{where}: цвет задаётся как #RRGGBB, а не {colour!r}")
    return x, y, w, h, colour


def _box(value: object, where: str) -> tuple[int, ...]:
    box = _list(value, where, _number)
    if len(box) != 4:
        raise SystemExit(f"{where}: expected [x, y, w, h]")
    return box


def parse_card(data: object, where: str, base_dir: Path, number: int) -> Card:
    """One card of the JSON file; logo paths are relative to ``base_dir``, ``number`` is the default ``reel``."""

    def logo(value: object, at: str) -> Path:
        name = _text(value, at)
        return SHIPPED_LOGOS.get(name) or base_dir / Path(name).expanduser()

    def hook(value: object, at: str) -> Hook:
        return _object(Hook, value, at, logos=lambda v, w: _list(v, w, logo), points=lambda v, w: _list(v, w, _text))

    def piece(value: object, at: str) -> Piece:
        return _object(Piece, value, at)

    if isinstance(data, dict):
        data = {"reel": number, **data}
    card = _object(
        Card, data, where,
        patches=lambda v, w: _list(v, w, lambda item, at: _object(Patch, item, at)),
        panels=lambda v, w: _list(v, w, _panel),
        pieces=lambda v, w: _list(v, w, piece),
        overlay=lambda v, w: _list(v, w, piece),
        logos=lambda v, w: _list(v, w, lambda item, at: _object(Logo, item, at, file=logo, erase=_box)),
        headline=lambda v, w: _object(Headline, v, w, logo=logo),
        hook=hook,
    )
    if not card.video:
        raise SystemExit(f"{where}.video: name the video file of this card")
    if not (card.hook or card.headline or card.pieces):
        raise SystemExit(f"{where}: нечего рисовать – нужен hook, headline или непустой pieces")
    return card


def load_cards(path: Path) -> tuple[Card, ...]:
    """Read the ``--cards`` file.

    Raises:
        SystemExit: the file is missing, is not JSON or does not describe cards.
    """
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"{path}: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("cards"), list) or not data["cards"]:
        raise SystemExit(f'{path}: expected {{"cards": [...]}}')
    cards = tuple(parse_card(c, f"cards[{i}]", path.resolve().parent, i + 1) for i, c in enumerate(data["cards"]))
    if len({c.reel for c in cards}) != len(cards):
        raise SystemExit(f"{path}: two cards have the same reel number, their files would overwrite each other")
    return cards


def final_name(card: Card) -> str:
    """File name of the final render: the card's video name with ``-final``."""
    return f"{Path(card.video).stem}-final.mp4"


def _file_key(path: Path) -> str:
    """One key per file on a case-insensitive disk (macOS): resolved, NFC, case folded."""
    return unicodedata.normalize("NFC", str(path.resolve())).casefold()


def check_outputs(cards: list[Card], out_dir: Path, final: bool, sources: list[Path]) -> None:
    """Refuse, before any render, two finals under one name and an output that is a link or a source file.

    Drafts are named by the card number, so several hook variants of one video are fine; finals are named after the
    video.

    Raises:
        SystemExit: a file of a card would write over another final, over a source or through a link.
    """
    keys = {_file_key(s) for s in sources}
    finals: set[str] = set()
    for card in cards if final else []:
        key = unicodedata.normalize("NFC", final_name(card)).casefold()
        if key in finals:
            raise SystemExit(f"Две карточки дают один файл {final_name(card)} – соберите по одной через --reels")
        finals.add(key)
    for card in cards:
        n = card.reel
        names = [final_name(card)] if final else [f"hook-draft-{n}.mp4", f"hook-draft-{n}.png"]
        names += [f"work/{stem}-{n}.png" for stem in ("frame", "tile", "hook-card", "base")]
        names.append(f"work/layer-{n}.json")
        for path in (out_dir / name for name in names):
            if path.is_symlink():
                raise SystemExit(f"{path} – это ссылка, запись по ней запрещена")
            if _file_key(path) in keys or any(path.exists() and s.exists() and path.samefile(s) for s in sources):
                raise SystemExit(f"{path} перезапишет исходный файл – укажите другую папку --out")


def hook_seconds(kinds: str, cap: float = MAX_HOOK) -> float:
    """Seconds the static hook stays: up to the first frame that is not a split frame, at most ``cap``."""
    split = len(kinds) - len(kinds.lstrip("S"))
    return min(split / FPS, cap)


def card_top(card: Card) -> int:
    """Top y of the topmost paper card in the layer."""
    tops = [p.to_y + max(0, CARD_TOP - p.y) for p in card.pieces]
    if card.hook:
        tops.append(HOOK_TITLE[1])
    if card.headline:
        tops.append(card.headline.y)
    return min(tops)


def layout_errors(card: Card) -> list[str]:
    """Static checks of a card layout: right under the safe zone, above the seam, grid continuity, logo files."""
    errors = []
    top = card_top(card)
    if not SAFE_TOP <= top <= SAFE_TOP + 16:
        errors.append(f"cards start at y {top}, not right under the safe zone (y {SAFE_TOP})")
    for p in card.pieces:
        if p.to_y + p.h > KEEP_SEAM or p.to_x + p.w > W or p.x + p.w > W or p.y + p.h > TOP_H:
            errors.append(f"{p} leaves the top half")
        if (p.to_y - p.y - card.phase) % GRID_CELL:
            errors.append(f"{p} breaks the grid (phase {card.phase})")
    for lg in card.logos:
        if not lg.file.is_file():
            errors.append(f"logo {lg.file} is missing")
        if lg.y < SAFE_TOP or lg.y + lg.size > KEEP_SEAM:
            errors.append(f"logo {lg} outside the card area")
    if card.headline and card.headline.y + card.headline.h > KEEP_SEAM:
        errors.append("headline card below the seam")
    if card.headline and not card.headline.logo.is_file():
        errors.append(f"logo {card.headline.logo} is missing")
    if card.hook:
        hook = card.hook
        if not hook.logos or not hook.title or not 2 <= len(hook.points) <= 4:
            errors.append("a hook needs a logo, a headline and 2-4 points")
        for f in hook.logos:
            if not f.is_file():
                errors.append(f"logo {f} is missing")
        if BAR[1] + BAR[3] > KEEP_SEAM:
            errors.append("bar below the seam")
    return errors


def patch_graph(card: Card) -> str:
    """Filter graph: input 0 is the base frame, input k (k >= 1) the frame of patch k-1; output [top] is 1080x960."""
    parts = [f"[0:v]crop={W}:{TOP_H}:0:0[b0]"]
    cur = "b0"
    for k, p in enumerate(card.patches, start=1):
        parts.append(f"[{k}:v]crop={p.w}:{p.h}:{p.x}:{p.y}[p{k}]")
        parts.append(f"[{cur}][p{k}]overlay={p.x}:{p.y}[b{k}]")
        cur = f"b{k}"
    parts.append(f"[{cur}]format=rgb24[top]")
    return ";".join(parts)


def _piece(p: Piece) -> dict[str, object]:
    return {"kind": "piece", "x": p.x, "y": p.y, "w": p.w, "h": p.h, "toX": p.to_x, "toY": p.to_y}


def layer_items(card: Card) -> list[dict[str, object]]:
    """Ordered paint items of ``hook_card_layer.mjs``: pieces, the seam, erasers, moved words, logos, the headline."""
    items: list[dict[str, object]] = [{"kind": "rect", "x": x, "y": y, "w": w, "h": h, "color": c}
                                      for x, y, w, h, c in card.panels]
    items += [_piece(p) for p in card.pieces]
    if card.hook:
        items += hook_items(card.hook)
    items.append(_piece(Piece(0, KEEP_SEAM, W, TOP_H - KEEP_SEAM, 0, KEEP_SEAM)))
    for lg in card.logos:
        if lg.erase:
            x, y, w, h = lg.erase
            items.append({"kind": "rect", "x": x, "y": y, "w": w, "h": h, "color": PAPER})
    items += [_piece(p) for p in card.overlay]
    items += [{"kind": "logo", "file": str(lg.file), "x": lg.x, "y": lg.y, "size": lg.size, "multiply": lg.multiply}
              for lg in card.logos]
    if card.headline:
        hl = card.headline
        items.append({"kind": "card", "x": hl.x, "y": hl.y, "w": hl.w, "h": hl.h, "text": hl.text,
                      "logo": str(hl.logo), "logoSize": hl.logo_size, "font": hl.font})
    return items


COLOUR_CHUNKS = (b"gAMA", b"cHRM", b"cICP", b"iCCP", b"sRGB")


def strip_colour_chunks(png: Path) -> None:
    """Drop the colour chunks ffmpeg copies from the video tags (gAMA, cHRM, cICP ...).

    Chrome colour-manages a PNG with these chunks and darkens the dark grid (#12130B -> #060602); ffmpeg ignores
    them, so without them both see the same pixel values.
    """
    data = png.read_bytes()
    out, i = bytearray(data[:8]), 8
    while i < len(data):
        size = int.from_bytes(data[i:i + 4], "big")
        kind = data[i + 4:i + 8]
        if kind not in COLOUR_CHUNKS:
            out += data[i:i + 12 + size]
        i += 12 + size
    png.write_bytes(bytes(out))


def render_layer(card: Card, src: Path, work: Path, png: Path) -> None:
    """Still top half: the patched frame and its grid tile (ffmpeg), then the composition (headless Chrome)."""
    frame = work / f"frame-{card.reel}.png"
    cmd = ["ffmpeg", "-v", "error", "-y", "-ss", f"{card.base:.3f}", "-i", str(src)]
    for p in card.patches:
        cmd += ["-ss", f"{p.t:.3f}", "-i", str(src)]
    cmd += ["-filter_complex", patch_graph(card), "-map", "[top]", "-frames:v", "1", str(frame)]
    subprocess.run(cmd, check=True)
    tile = work / f"tile-{card.reel}.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(frame), "-vf", f"crop={W}:{GRID_TILE}:0:0", str(tile)],
                   check=True)
    for png_in in (frame, tile):
        strip_colour_chunks(png_in)
    spec = work / f"layer-{card.reel}.json"
    spec.write_text(json.dumps({"src": str(frame), "tile": str(tile), "phase": card.phase,
                                "items": layer_items(card)}, ensure_ascii=False), encoding="utf-8")
    out = subprocess.run(["node", str(SCRIPTS / "hook_card_layer.mjs"), str(spec), str(png)],
                         check=True, capture_output=True, text=True)
    LOG.info("reel %d layer: %s", card.reel, out.stdout.strip())


def make_draft(card: Card, src: Path, out_dir: Path, work: Path, debug: bool) -> None:
    """Build hook-draft-N.mp4 (the first 4 s of the reel) and hook-draft-N.png (``card.still``)."""
    bad = layout_errors(card)
    if bad:
        raise SystemExit(f"reel {card.reel}: {'; '.join(bad)}")
    kinds = frame_kinds(src, 0.0)
    hook_src = hook_seconds(kinds)
    LOG.info("reel %d: kinds %s, hook %.2f s", card.reel, kinds[:60], hook_src)
    if hook_src < 1.0:
        raise SystemExit(f"reel {card.reel}: split scene too short for a hook ({hook_src:.2f} s)")
    if not (card.base < hook_src and card.still < hook_src):
        raise SystemExit(f"reel {card.reel}: base {card.base} s or still {card.still} s outside the static hook")
    layer = work / f"hook-card-{card.reel}.png"
    render_layer(card, src, work, layer)
    if debug:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{card.base:.3f}", "-i", str(src), "-vf",
                        f"crop={W}:{TOP_H}:0:0", "-frames:v", "1", str(work / f"base-{card.reel}.png")], check=True)
    mp4 = out_dir / f"hook-draft-{card.reel}.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-t", f"{OUT_SECONDS:.3f}", "-i", str(src), "-loop", "1", "-i", str(layer),
         "-filter_complex", final_video_graph(hook_src), "-map", "[v]", "-map", "0:a", "-t", f"{OUT_SECONDS:.3f}",
         "-r", str(FPS),
         "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-c:a", "aac", "-b:a", "192k",
         "-movflags", "+faststart", str(mp4)],
        check=True,
    )
    png = out_dir / f"hook-draft-{card.reel}.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{card.still:.3f}", "-i", str(mp4), "-frames:v", "1",
                    str(png)], check=True)
    LOG.info("reel %d -> %s, %s (still %.2f s)", card.reel, mp4.name, png.name, card.still)


TARGET_LUFS = -14.0
TARGET_TP = -1.0
ENCODE_TP = -1.5  # the AAC encode adds up to ~0.1 dB of true peak
AUDIO_RATE = 48000


def final_video_graph(hook_src: float, fade: float = 0.0) -> str:
    """Video graph of a draft and the final: the still layer over the hook seconds of the reel, no speed change.

    ``fade`` > 0 (ads smoothness pass): the layer dissolves over ``fade`` seconds from ``hook_src`` while the
    reel's own soft transition runs under it, instead of vanishing on one frame.
    """
    if fade <= 0:
        return f"[0:v][1:v]overlay=0:0:enable='lt(t,{hook_src:.3f})':eof_action=pass:shortest=1,format=yuv420p[v]"
    return (f"[1:v]format=rgba,fade=t=out:st={hook_src:.3f}:d={fade:.3f}:alpha=1[hk];"
            f"[0:v][hk]overlay=0:0:enable='lt(t,{hook_src + fade:.3f})':eof_action=pass:shortest=1,format=yuv420p[v]")


def parse_loudnorm(stderr: str) -> dict[str, str]:
    """The last JSON block of ffmpeg ``loudnorm`` (``print_format=json``) as strings.

    Raises:
        ValueError: no loudnorm block in ``stderr``.
    """
    for block in reversed(re.findall(r"\{[^{}]*\}", stderr)):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        if isinstance(data, dict) and "input_i" in data:
            return {str(k): str(v) for k, v in data.items()}
    raise ValueError("no loudnorm JSON block in the ffmpeg output")


def final_audio_filter(measured: dict[str, str] | None) -> str:
    """Audio chain of the final: loudnorm only (measuring pass when ``measured`` is None)."""
    norm = f"loudnorm=I={TARGET_LUFS:g}:TP={ENCODE_TP:g}"
    if measured:
        norm += (f":measured_I={measured['input_i']}:measured_TP={measured['input_tp']}"
                 f":measured_LRA={measured['input_lra']}:measured_thresh={measured['input_thresh']}"
                 f":offset={measured['target_offset']}:linear=true")
    return f"{norm}:print_format=json"


def measure(path: Path, audio_filter: str) -> dict[str, str]:
    """Run a loudnorm measuring pass over the audio of ``path`` through ``audio_filter``."""
    done = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vn", "-af", audio_filter,
                           "-f", "null", "-"], capture_output=True, text=True, check=True)
    return parse_loudnorm(done.stderr)


def make_final(card: Card, src: Path, out_dir: Path, work: Path, hook_end: float | None = None, fade: float = 0.0) -> Path:
    """Build ``<video name>-final.mp4``: the hook over the reel, -14 LUFS / -1 dBTP.

    ``hook_end``: the end of the hook shot from the plan (a soft transition blurs the frame kinds, and a split after the hook
    split is not a cut the frames can see); ``fade``: the layer dissolves over that many seconds from ``hook_end``.
    """
    bad = layout_errors(card)
    if bad:
        raise SystemExit(f"reel {card.reel}: {'; '.join(bad)}")
    hook_src = hook_seconds(frame_kinds(src, 0.0))
    if hook_end is not None:
        hook_src = min(hook_src, hook_end) if fade <= 0 else min(hook_end, MAX_HOOK)
    if hook_src < 1.0 or card.base >= hook_src:
        raise SystemExit(f"reel {card.reel}: split scene too short or base outside it ({hook_src:.2f} s)")
    layer = work / f"hook-card-{card.reel}.png"
    render_layer(card, src, work, layer)
    first = measure(src, final_audio_filter(None))
    mp4 = out_dir / final_name(card)
    graph = f"{final_video_graph(hook_src, fade)};[0:a]{final_audio_filter(first)}[a]"
    done = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-y", "-i", str(src), "-loop", "1", "-i", str(layer),
         "-filter_complex", graph, "-map", "[v]", "-map", "[a]", "-r", str(FPS),
         "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-c:a", "aac", "-b:a", "192k", "-ar", str(AUDIO_RATE),
         "-movflags", "+faststart", str(mp4)],
        capture_output=True, text=True, check=True,
    )
    mode = parse_loudnorm(done.stderr).get("normalization_type", "")
    after = measure(mp4, f"loudnorm=I={TARGET_LUFS:g}:TP={TARGET_TP:g}:print_format=json")
    LOG.info("reel %d -> %s: hook %.2f s of the final, before %s LUFS / %s dBTP, after %s LUFS / %s dBTP (%s)",
             card.reel, mp4.name, hook_src, first["input_i"], first["input_tp"], after["input_i"],
             after["input_tp"], mode)
    return mp4


def main(argv: list[str] | None = None) -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cards", type=Path, required=True,
                        help="JSON file with the cards (examples/hook-cards.example.json)")
    parser.add_argument("--input", type=Path, required=True, help="folder with the videos named in the cards")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--reels", type=int, nargs="*", default=None, help="card numbers to build (default: all)")
    parser.add_argument("--debug", action="store_true", help="also write the base frames to <out>/work")
    parser.add_argument("--final", action="store_true",
                        help="<video name>-final.mp4: the whole reel with the hook, -14 LUFS")
    parser.add_argument("--hook-end", type=float, default=None, help="end of the hook shot (s), from reel-meta.json; one reel per run")
    parser.add_argument("--fade", type=float, default=0.0, help="dissolve the hook layer over this many seconds (soft transition)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    every_card = load_cards(args.cards)
    cards = [c for c in every_card if args.reels is None or c.reel in args.reels]
    missing = [str(args.input / c.video) for c in cards if not (args.input / c.video).is_file()]
    if missing or not cards:
        raise SystemExit(f"video not found: {', '.join(missing)}" if missing else "no cards with these numbers")
    sources = [args.cards, *(args.input / c.video for c in every_card)]
    for c in every_card:
        sources += [lg.file for lg in c.logos] + ([c.headline.logo] if c.headline else [])
        sources += list(c.hook.logos) if c.hook else []
    check_outputs(cards, args.out, args.final, sources)
    args.out.mkdir(parents=True, exist_ok=True)
    work = args.out / "work"
    work.mkdir(exist_ok=True)
    for card in cards:
        src = args.input / card.video
        if args.final:
            make_final(card, src, args.out, work, args.hook_end, args.fade)
        else:
            make_draft(card, src, args.out, work, args.debug)

if __name__ == "__main__":
    main()
