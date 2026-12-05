"""Static hook drafts v5: logo, big headline and points, laid out like the owner's example.

v6 (owner 02.12.2026): texts only, the layout of v5 stays. Every hook gets three concrete points and a bar text given
by the owner word for word (reels 1, 2, 3, 5); reel 4 keeps its texts and gets the coloured Codex logo back after
point 1 «Скачать Codex» and in the bottom bar, as in the owner's example. All points fit one line at 50 px.

v5 (owner 02.12.2026): the owner showed the v4 hook of reel 4 as the good example («Да, надо: лого, иметь заголовок и
пункты») and asked every hook to have the same three parts: the coloured logo(s) of the tool, a big headline with the
tool name first and a short list of 2-4 points; the bottom bar of the example is kept too. Reels 1, 2, 3, 5 are drawn
as a ``Hook`` (all in headless Chrome, the geometry measured on the reel 4 layer: headline card y 276-426, lime number
circles d 80 at pitch 99, bar y 774-924), so no card is half empty and the block fills the top half from the safe zone
to the seam. Reel 4 keeps its v4 layer with the Codex logo only in the headline card.

History (v4):

The owner rejected the white plates of v2 and asked for the hook "as we did it last time" (the reel's own hook card of the
``hc_*`` scenes: Inter Tight, warm paper cards, lime marker, the dark grid) but static and placed at the top (v3).
v4 keeps that and adds: every Claude / Codex mention in a card gets its real logo in the brand colour
(files in ``assets/brand-logos``, copied unaltered from the owner's projects, never drawn), the card block sits right under
the top 14 % safe zone, reel 4 gets the headline card «Codex за выходные» and the final state of its checklist (the number
slots filled), and the PNG still is taken at a moment of the static hook where the eyes are open.

Every finished reel opens with a split scene: the hook card on the dark grid (top half, y 0..960, the cards at y ~141..750
and the spoken caption under them) and the face in the bottom half. For each reel the script:

1. takes one frame where the card is complete (``base``) and paints over the pointer with the same pixels from a frame
   where that spot is clean (``patches``);
2. composes the still top half in headless Chrome (``hook_card_layer.mjs``): a clean grid repeated from the frame's empty
   rows, the card block (or, for reel 4, its rows) moved under the safe zone without the caption, the coloured logos
   and the headline card; every piece moves by the grid phase (mod 54), so the grid stays continuous;
3. lays this still top half over the reel from 0 s until the split scene ends (the reel's own cut, at most
   ``MAX_HOOK_SRC`` s of the source), so the face of the bottom half talks under it; after that the reel goes on as is;
4. writes ``hook-draft-N.mp4`` (first 4 s at x1.4: setpts=PTS/1.4, atempo=1.4) and ``hook-draft-N.png`` (``Card.still``).

Final render (``--final``, owner 02.12.2026, after the v6 drafts were accepted): the same still top half over
the hook seconds of the WHOLE reel, the rest of the reel unchanged, then the whole reel sped up x1.4 as the last step and
the audio brought to -14 LUFS / -1 dBTP (two ``loudnorm`` passes on the sped-up audio, ``linear=true``, 48 kHz):
``reklama-rolik-N-final.mp4``.

New order (owner 02.12.2026, replaces «x1.4 last»): the cut is sped up x1.4 BEFORE the graphics
(``speed_first.py``) and the reel is built on the sped-up timeline, so ``--final`` takes that reel and does NOT speed it
up again: the hook layer over its first split seconds (at most ``MAX_HOOK_FINAL`` = 3 s), then loudness only. Finished
graphics are never sped up. (Drafts still preview over a pre-speed render: 4 s at x1.4.)

Usage:
    python3 hook_card_drafts.py --input <dir with reklama-rolik-N.mp4> --out <dir> [--reels 1 2] [--debug] [--final]
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import subprocess
from dataclasses import dataclass, field, replace
from pathlib import Path

import hook_drafts as hd

LOG = logging.getLogger("hook_card_drafts")

SPEED = hd.SPEED
OUT_SECONDS = hd.OUT_SECONDS
SRC_SECONDS = hd.SRC_SECONDS
FPS = 30
W, TOP_H = 1080, 960  # the split scene: graphics on top of y 960, face below
GRID_TILE = 108  # rows 0..108 of the top half are the empty grid (cell 54 px), two cells high
GRID_CELL = 54
SAFE_TOP = int(0.14 * 1920)  # 268
CARD_TOP = 141  # top of the paper cards in the split scene
SHIFT = 135  # the cards move from y 141 to 276, right under the safe zone (v3: 162, a dark strip above)
KEEP_SEAM = 948  # rows from here down stay as in the frame (the seam line of the split)
MAX_HOOK_SRC = 4.2  # 3 s of the draft at x1.4
MAX_HOOK_FINAL = 3.0  # the same 3 s on a reel already built on the sped-up timeline
PAPER = "#FDFBF7"  # the paper of the reels' cards (measured on the frames)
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
    """Hook drawn in Chrome like the owner's example: headline card, numbered points, bottom bar (layer coordinates).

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
    """One reel: the frame with the complete hook card, the patches that clean it and the layout of the still.

    ``panels`` (x, y, w, h, colour) are flat fills painted on the grid first (the dark row panel of reel 4, where the
    reel covers the grid); ``pieces`` are painted next, in order; ``phase`` is the grid phase, every piece moves by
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


# Reel 4: the final state of the checklist at 3.9 s (numbers 1-3 in the slots, the bar full, «за выходные»), the rows
# packed under the headline card. In the reel the rows lie on a flat dark panel (x 56..1025, no grid lines), so the
# layout paints that panel and puts row strips on it: 100 px around the row centres 210 / 363 / 516, up to x 760 (the
# pointer at x ~935 stays out). Every dy is 12 (mod 54), the grid phase of this layout.
R4_PHASE = 12
R4_ROWS = ((160, 282), (313, 228), (466, 174))  # (source top of a row strip, dy)
R4_TILE_DY = 174  # the «Codex» tile (y 600..750, its shadow to ~770)
R4_PANEL = (56, 432, 970, 590 + R4_TILE_DY - 432, "#12130B")  # from under the headline card down to the tile piece

CARDS: tuple[Card, ...] = (
    # v5 texts: the tool first (the hook texts of hook_drafts.py), the points from the reel's own hook card.
    Card(1, 1.2, (Patch(380, 180, 90, 100, 0.3),), "card: 01-04 Агенты/Жизнь/Проекты/Бизнес, «2027 год»",
         hook=Hook("Claude и Codex", (CLAUDE, CODEX),
                   ("Сделать агента под задачу", "Запустить проект за вечер", "Автоматизировать рутину"),
                   "Лучшие агенты", "2027")),
    Card(2, 0.0, (Patch(910, 660, 110, 100, 0.9),), "card: Claude, Codex, Выходные, «Как изучить / За выходные»",
         hook=Hook("Claude и Codex", (CLAUDE, CODEX),
                   ("Поставить Claude Code", "Подключить Codex", "Собрать первого агента"), "Освоить",
                   "за выходные")),
    Card(3, 0.0, (Patch(910, 660, 110, 100, 0.9),), "card: Claude, Выходные, «Как изучить / За выходные»",
         hook=Hook("Claude за выходные", (CLAUDE,),
                   ("Поставить Claude Code", "Дать первую задачу", "Получить готовый результат"), "Первая задача",
                   "за выходные")),
    Card(4, 3.9, (), "«Codex за выходные», 1 Скачать Codex, 2 Настроить AGENTS.md, 3 Собрать дашборд, Codex",
         panels=(R4_PANEL,),
         pieces=(*(Piece(80, y, 680, 100, 80, y + dy) for y, dy in R4_ROWS),
                 Piece(40, 590, 1000, 182, 40, 590 + R4_TILE_DY)),
         logos=(  # v6: the Codex logo after «Скачать Codex» and in the bar again, as in the owner's example
             Logo(CODEX, 562, 210 + R4_ROWS[0][1] - 32, 64),  # after «Скачать Codex» (the text ends at x 549)
             Logo(CODEX, 96, 657 + R4_TILE_DY - 33, 66, (98, 626 + R4_TILE_DY, 150, 62), multiply=True),  # bar
         ),
         overlay=(Piece(104, 632, 136, 50, 166, 632 + R4_TILE_DY),),  # the bar's «Codex», moved right of its logo
         headline=Headline("Codex за выходные", CODEX),
         phase=R4_PHASE, still=0.7),  # at 0.5 s the eyes are half closed, at 0.7 s open
    Card(5, 0.6, (Patch(380, 200, 90, 110, 0.0), Patch(40, 550, 460, 210, 1.5)),
         "card: Внедрить, Свой бизнес, 2027 год, «2027 / Агенты в бизнес»",
         hook=Hook("AI-агенты в бизнесе", (CLAUDE, CODEX),
                   ("Найти рутину для агента", "Собрать агента для заявок", "Запустить в работу"), "Ваш бизнес",
                   "в 2027")),
)


def hook_seconds(kinds: str, cap: float = MAX_HOOK_SRC) -> float:
    """Source seconds the static hook stays: up to the first frame that is not a split frame, at most ``cap``."""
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
    """Build hook-draft-N.mp4 (4 s at x1.4) and hook-draft-N.png (``card.still``)."""
    bad = layout_errors(card)
    if bad:
        raise SystemExit(f"reel {card.reel}: {'; '.join(bad)}")
    kinds = hd.frame_kinds(src, 0.0)
    hook_src = hook_seconds(kinds)
    LOG.info("reel %d: kinds %s, hook %.2f s of the source (%.2f s of the draft)", card.reel, kinds[:60],
             hook_src, hook_src / SPEED)
    if hook_src < 1.0:
        raise SystemExit(f"reel {card.reel}: split scene too short for a hook ({hook_src:.2f} s)")
    if not (card.base < hook_src and card.still < hook_src / SPEED):
        raise SystemExit(f"reel {card.reel}: base {card.base} s or still {card.still} s outside the static hook")
    layer = work / f"hook-card-{card.reel}.png"
    render_layer(card, src, work, layer)
    if debug:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{card.base:.3f}", "-i", str(src), "-vf",
                        f"crop={W}:{TOP_H}:0:0", "-frames:v", "1", str(work / f"base-{card.reel}.png")], check=True)
    mp4 = out_dir / f"hook-draft-{card.reel}.mp4"
    graph = (f"[0:v][1:v]overlay=0:0:enable='lt(t,{hook_src:.3f})',format=yuv420p,setpts=PTS/{SPEED}[v];"
             f"[0:a]atempo={SPEED}[a]")
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-t", f"{SRC_SECONDS:.3f}", "-i", str(src), "-loop", "1", "-i", str(layer),
         "-filter_complex", graph, "-map", "[v]", "-map", "[a]", "-t", f"{OUT_SECONDS:.3f}", "-r", str(FPS),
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
ENCODE_TP = -1.5  # the AAC encode adds up to ~0.1 dB of true peak (reels 4, 5 came out at -0.95 with -1.0)
AUDIO_RATE = 48000


def final_video_graph(hook_src: float, fade: float = 0.0) -> str:
    """Video graph of the final: the still layer over the hook seconds of the reel, no speed change.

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
    """Audio chain of the final: loudnorm only, the audio is already sped up (measuring pass when ``measured`` is None)."""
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


def on_sped_timeline(card: Card, factor: float = SPEED) -> Card:
    """The card with its frame times (``base``, patch ``t``, ``still``) moved to a reel built on the sped-up cut.

    ``CARDS`` keep the times of the pre-speed renders the drafts were made from; since the final takes a
    reel whose every word (and so every scene state) comes ``factor`` times earlier: reel 4's complete checklist at
    3.9 s is at 2.79 s there, inside its 2.83 s split.
    """
    return replace(card, base=round(card.base / factor, 3), still=round(card.still / factor, 3),
                   patches=tuple(replace(p, t=round(p.t / factor, 3)) for p in card.patches))


def make_final(card: Card, src: Path, out_dir: Path, work: Path, hook_end: float | None = None, fade: float = 0.0) -> Path:
    """Build reklama-rolik-N-final.mp4: v6 hook over a reel built on the sped-up cut, -14 LUFS / -1 dBTP.

    ``hook_end``: the end of the hook shot from the plan (a soft transition blurs the frame kinds, and a split after the hook
    split is not a cut the frames can see); ``fade``: the layer dissolves over that many seconds from ``hook_end``.
    """
    card = on_sped_timeline(card)
    bad = layout_errors(card)
    if bad:
        raise SystemExit(f"reel {card.reel}: {'; '.join(bad)}")
    hook_src = hook_seconds(hd.frame_kinds(src, 0.0), MAX_HOOK_FINAL)
    if hook_end is not None:
        hook_src = min(hook_src, hook_end) if fade <= 0 else min(hook_end, MAX_HOOK_FINAL)
    if hook_src < 1.0 or card.base >= hook_src:
        raise SystemExit(f"reel {card.reel}: split scene too short or base outside it ({hook_src:.2f} s)")
    layer = work / f"hook-card-{card.reel}.png"
    render_layer(card, src, work, layer)
    first = measure(src, final_audio_filter(None))
    mp4 = out_dir / f"reklama-rolik-{card.reel}-final.mp4"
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


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--reels", type=int, nargs="*", default=[c.reel for c in CARDS])
    parser.add_argument("--debug", action="store_true", help="also write the base frames to <out>/work")
    parser.add_argument("--final", action="store_true",
                        help="reel built on the sped-up cut: reklama-rolik-N-final.mp4 (no speed-up, -14 LUFS)")
    parser.add_argument("--hook-end", type=float, default=None, help="end of the hook shot (s), from reel-meta.json; one reel per run")
    parser.add_argument("--fade", type=float, default=0.0, help="dissolve the hook layer over this many seconds (soft transition)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    args.out.mkdir(parents=True, exist_ok=True)
    work = args.out / "work"
    work.mkdir(exist_ok=True)
    for card in CARDS:
        if card.reel in args.reels:
            src = args.input / f"reklama-rolik-{card.reel}.mp4"
            if args.final:
                make_final(card, src, args.out, work, args.hook_end, args.fade)
            else:
                make_draft(card, src, args.out, work, args.debug)


if __name__ == "__main__":
    main()
