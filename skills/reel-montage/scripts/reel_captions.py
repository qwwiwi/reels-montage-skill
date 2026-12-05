"""Caption groups: proofreading file, grouping into flashes that accumulate up to two lines, timing.

Canon (CANON.md, reference reels): uppercase, one font, about 60 px, 1-3 words per flash, accumulating up to two lines, every
word fades from semi-transparent to solid in about 0.3 s; the group clears when it is full, at a sentence end, at a pause or
at a shot change. Rules the code keeps:

* the text is the re-recognised speech; only single-word fixes are allowed (proofreading file);
* a group never crosses a shot change (the layout under it changes);
* neighbouring groups keep a two-frame gap so the layout check sees one message per frame;
* a punch word (plan ``punch``) replaces the running caption for its window: the caption words inside the window are dropped, a group never spans
  the window, and every punch word is a one-word group (``punch=True``) shown in turn.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from pathlib import Path

import geometry as geo
import reel_plan as rp
from reel_plan import Plan, Word

TWO_FRAMES = 2 / rp.FPS
CAPTION_MODES = ("flash", "phrase")
PUNCH_EDGE = 0.02            # `to` is snapped to the frame grid: the word it points at (starting up to a frame earlier) is not part of the window


@dataclass(frozen=True)
class CaptionStyle:
    """Grouping and timing knobs; the defaults are the canon values."""

    max_words_per_line: int = 3
    max_lines: int = 2
    max_chars: int = 17           # per line, so that a 60 px uppercase line stays clear of the button column
    gap_break: float = 0.35       # a silence this long between words ends the group
    lead: float = 0.04            # group appears this early
    hold: float = 0.30            # and stays this long after the last word
    fade: float = 0.25            # a word goes from semi-transparent to solid in this time
    fade_from: float = 0.55       # starting opacity of a word (0.3 read as a greyed caption on dark scenes, QA-v3 #5)
    hook_solid: float = 0.45      # in the group that starts at frame 0 the words spoken within this time are solid from t=0 (no fade)
    # Ads override (Argon on pass 2, owner): "phrase" shows a whole phrase at once instead of the canon's
    # word-by-word flashes, which at x1.4 changed every 200-300 ms. The hook shot (shot 0) keeps the canon flashes.
    mode: str = "flash"           # "flash" = canon; "phrase" = ads
    phrase_min_words: int = 3     # a phrase closes on a natural pause only once it holds this many words
    phrase_max_words: int = 5
    phrase_min_s: float = 1.0     # every phrase stays on screen at least this long (short ones are merged into a neighbour)
    phrase_fade: float = 0.14     # the whole box fades in (and out) in this time
    phrase_hold_gap: float = 1.2  # the phrase stays up until the next one when the speaker pauses less than this
    # Lines of a phrase over a split or the speaker (the visual's caption band stays at the canon 17 characters: the button
    # column starts at x 950 there). At 3.5 words/s two lines of 17 characters hold < 1 s of speech; 20 characters (≈ 860 px
    # of 60 px uppercase, the frame margin allows 1000) and 4 words a line hold 1.1-1.3 s.
    phrase_max_chars: int = 17
    phrase_max_lag: float = 0.0   # a phrase may come up this much after its first word so the one before it stays phrase_min_s
    phrase_words_per_line: int = 3

    def __post_init__(self) -> None:
        if self.mode not in CAPTION_MODES:
            raise ValueError(f"captions.mode must be one of {CAPTION_MODES}, got {self.mode!r}")
        if not 1 <= self.phrase_min_words <= self.phrase_max_words <= max(self.max_words_per_line, self.phrase_words_per_line) * self.max_lines:
            raise ValueError("captions: need 1 <= phrase_min_words <= phrase_max_words <= words per line * max_lines")
        if not 10 <= self.phrase_max_chars <= 22 or not 1 <= self.phrase_words_per_line <= 4:
            raise ValueError("captions: phrase_max_chars must be 10-22 and phrase_words_per_line 1-4 (frame margin 40 px)")
        if not 0.0 < self.phrase_fade <= 0.5 or self.phrase_min_s < 0.0:
            raise ValueError("captions: phrase_fade must be in (0, 0.5] s and phrase_min_s >= 0")


@dataclass(frozen=True)
class Group:
    """One caption group: lines of words, shown from ``start`` to ``end``; words appear at their own times."""

    id: str
    lines: tuple[tuple[Word, ...], ...]
    start: float
    end: float
    shot_type: str
    shot: int
    punch: bool = False         # a key word shown large instead of the running caption

    @property
    def words(self) -> tuple[Word, ...]:
        """All words in reading order."""
        return tuple(w for line in self.lines for w in line)

    @property
    def text(self) -> str:
        """Display text (lines joined by a space)."""
        return " ".join(w.w for w in self.words)


# ---- proofreading file ---------------------------------------------------------------------

def write_proofread(words: list[Word], path: Path) -> None:
    """Write the editable file: ``index<TAB>time<TAB>word``, one recognised word per line."""
    lines = ["# Proofreading: change ONLY the third column, one word for one word.",
             "# No lines may be added, removed or merged. Replace a single word (e.g. «код» -> «Claude»)."]
    lines += [f"{i}\t{w.start:.2f}\t{w.w}" for i, w in enumerate(words)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def read_proofread(path: Path, words: list[Word]) -> tuple[list[Word], list[tuple[int, str, str]]]:
    """Apply the edited file to the recognised words.

    Returns:
        The corrected words and the list of ``(index, before, after)`` changes.

    Raises:
        rp.PlanError: when a line was added, removed, renumbered or holds more than one word
            (phrase replacement is not allowed: the video must not lie).
    """
    rows = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln and not ln.startswith("#")]
    if len(rows) != len(words):
        raise rp.PlanError(f"proofreading file has {len(rows)} lines, expected {len(words)}: single-word fixes only")
    out: list[Word] = []
    changes: list[tuple[int, str, str]] = []
    for i, (row, w) in enumerate(zip(rows, words)):
        parts = row.split("\t")
        if len(parts) != 3 or int(parts[0]) != i:
            raise rp.PlanError(f"line {i}: bad format or index: {row!r}")
        new = parts[2].strip()
        if not new or re.search(r"\s", new):
            raise rp.PlanError(f"line {i}: «{new}» is not a single word")
        if new != w.w:
            changes.append((i, w.w, new))
        out.append(rp.Word(new, w.start, w.end))
    return out, changes


# ---- grouping ------------------------------------------------------------------------------

def _ends_sentence(token: str) -> bool:
    return token.rstrip("»\"')").endswith((".", "!", "?", "…"))


def build_groups(words: list[Word], plan: Plan, style: CaptionStyle = CaptionStyle()) -> list[Group]:
    """Group the words into accumulating flashes and time them.

    A new group starts when the shot changes, there is a pause longer than ``gap_break``, the previous word ended a
    sentence, or the group already holds ``max_lines`` full lines.

    ``style.mode == "phrase"`` (ads): the hook shot keeps these flashes, every later shot gets phrases (``_phrase_groups``).
    """
    if style.mode == "phrase":
        hook = [w for w in words if plan.shot_index(w.start) == 0]
        flashes = build_groups(hook, plan, replace(style, mode="flash")) if hook else []
        return _phrase_groups([w for w in words if plan.shot_index(w.start) > 0], plan, style, flashes)
    raw: list[tuple[list[list[Word]], int]] = []      # (lines, shot index)
    cur: list[list[Word]] = []
    cur_shot = -1
    cur_behind = 0
    prev: Word | None = None
    for w in words:
        if any(p.start - rp.PUNCH_ANCHOR_SLACK <= w.start < p.end - PUNCH_EDGE for p in plan.punches):
            continue                                       # the punch word replaces the caption while it is on screen
        shot = plan.shot_index(w.start)
        behind = sum(1 for p in plan.punches if w.start >= p.end - PUNCH_EDGE)     # punch windows already passed: a group never spans one
        new_group = not cur
        if cur:
            gap = w.start - prev.end > style.gap_break if prev else False
            full_line = (len(cur[-1]) >= style.max_words_per_line
                         or len(" ".join(x.w for x in cur[-1] + [w])) > style.max_chars)
            if shot != cur_shot or behind != cur_behind or gap or _ends_sentence(prev.w if prev else "") \
                    or (full_line and len(cur) >= style.max_lines):
                raw.append((cur, cur_shot))
                new_group = True
        if new_group:
            cur, cur_shot, cur_behind = [[w]], shot, behind
        elif len(cur[-1]) < style.max_words_per_line and len(" ".join(x.w for x in cur[-1] + [w])) <= style.max_chars:
            cur[-1].append(w)
        else:
            cur.append([w])
        prev = w
    if cur:
        raw.append((cur, cur_shot))
    return _time(raw, plan, style)


def _time(raw: list[tuple[list[list[Word]], int]], plan: Plan, style: CaptionStyle) -> list[Group]:
    out: list[Group] = []
    for n, (lines, shot_i) in enumerate(raw):
        shot = plan.shots[shot_i]
        first, last = lines[0][0], lines[-1][-1]
        start = max(rp.snap(first.start - style.lead), shot.start)
        end = min(rp.snap(last.end + style.hold), shot.end)
        for p in plan.punches:                 # a group that follows a punch window starts after it (the gap loop below trims the punch's last word)
            if first.start >= p.end - PUNCH_EDGE:
                start = max(start, p.end)
                end = max(end, start + 1 / rp.FPS)
        out.append(Group(f"c{n:03d}", tuple(tuple(line) for line in lines), start, end, shot.type, shot_i))
    if plan.punches:
        out = sorted(out + _punch_groups(plan, style), key=lambda g: g.start)
    for i in range(len(out) - 1):          # two-frame gap before the next group
        a, b = out[i], out[i + 1]
        limit = rp.snap(b.start - TWO_FRAMES)
        if a.end > limit:
            out[i] = replace(a, end=max(limit, a.start + 1 / rp.FPS))
    return out


def _layout(ws: list[Word], style: CaptionStyle) -> list[list[Word]] | None:
    """Lines of a phrase under the canon's line limits (words and characters per line, lines), None when it does not fit."""
    lines: list[list[Word]] = [[]]
    for w in ws:
        line = lines[-1]
        if line and (len(line) >= style.max_words_per_line or len(" ".join(x.w for x in line + [w])) > style.max_chars):
            lines.append([])
        lines[-1].append(w)
    return lines if len(lines) <= style.max_lines else None


def _closes_clause(token: str) -> bool:
    return token.rstrip("»\"')").endswith((".", "!", "?", "…", ",", ":", ";", "—", "–"))


def _phrases(words: list[Word], begin: float, limit: float, style: CaptionStyle) -> list[list[Word]]:
    """Split one segment (one shot, no punch window inside) into phrases: the cheapest cut by dynamic programming.

    A phrase is on screen from its first word (``lead`` early, not before ``begin``) until two frames before the next phrase,
    the last one until ``limit`` (end of the shot or the next punch window). Costs, from heavy to light: on screen shorter
    than ``phrase_min_s`` (Argon: 1-1.5 s per caption), fewer than ``phrase_min_words`` or more than ``phrase_max_words``
    words, a break that is not a natural pause (sentence end, comma, silence longer than ``gap_break``), a sentence end
    inside a phrase. A phrase must fit the caption lines (``_layout``); one word that does not is a phrase of its own.
    """
    n = len(words)

    def shown(i: int, j: int) -> float:
        start = max(words[i].start - style.lead, begin)
        end = words[j].start - style.lead - TWO_FRAMES if j < n else limit
        return end - start

    def cost(i: int, j: int) -> float | None:
        ws = words[i:j]
        if j - i > 1 and _layout(ws, style) is None:
            return None
        c = 0.0
        d = shown(i, j)
        if d < style.phrase_min_s:
            c += 10.0 + 100.0 * (style.phrase_min_s - d)
        k = j - i
        if k < style.phrase_min_words:
            c += 3.0 * (style.phrase_min_words - k)
        elif k > style.phrase_max_words:
            c += 3.0 * (k - style.phrase_max_words)
        if j < n:
            last = words[j - 1]
            if _ends_sentence(last.w):
                pass
            elif _closes_clause(last.w) or words[j].start - last.end > style.gap_break:
                c += 0.5
            else:
                c += 2.0
        c += 1.5 * sum(1 for w in ws[:-1] if _ends_sentence(w.w))
        return c

    best: list[float] = [0.0] + [float("inf")] * n
    back = [0] * (n + 1)
    cap = style.max_words_per_line * style.max_lines
    for j in range(1, n + 1):
        for i in range(max(0, j - cap), j):
            c = cost(i, j)
            if c is not None and best[i] + c < best[j]:
                best[j], back[j] = best[i] + c, i
    out: list[list[Word]] = []
    j = n
    while j > 0:
        out.append(words[back[j]:j])
        j = back[j]
    return out[::-1]


def _phrase_groups(words: list[Word], plan: Plan, style: CaptionStyle, before: list[Group]) -> list[Group]:
    """Phrases of every shot after the hook, timed: each on screen from its first word (``lead`` early) until the next
    phrase of the same shot when the speaker goes on (pause < ``phrase_hold_gap``), else ``hold`` after its last word; at
    least ``phrase_min_s`` when the shot leaves room; never across a cut or a punch window; two frames between groups.
    """
    segments: dict[tuple[int, int], list[Word]] = {}
    for w in words:
        if any(p.start - rp.PUNCH_ANCHOR_SLACK <= w.start < p.end - PUNCH_EDGE for p in plan.punches):
            continue
        behind = sum(1 for p in plan.punches if w.start >= p.end - PUNCH_EDGE)
        segments.setdefault((plan.shot_index(w.start), behind), []).append(w)
    out: list[Group] = [g for g in before if not g.punch]     # the punch groups are added once, below
    n = len(out)
    for (shot_i, _), seg in sorted(segments.items(), key=lambda kv: kv[1][0].start):
        shot = plan.shots[shot_i]
        limit = shot.end
        for p in plan.punches:
            if seg[0].start < p.start:
                limit = min(limit, p.start)
        lay = style if shot.type == geo.SHOT_VISUAL else replace(style, max_chars=style.phrase_max_chars,
                                                                     max_words_per_line=style.phrase_words_per_line)
        phrases = _phrases(seg, shot.start, limit, lay)
        starts = [max(rp.snap(ph[0].start - style.lead), shot.start) for ph in phrases]
        for k in range(1, len(starts)):      # hold the previous phrase phrase_min_s, coming up at most phrase_max_lag late
            want = rp.snap(starts[k - 1] + style.phrase_min_s + TWO_FRAMES)
            starts[k] = min(max(starts[k], want), rp.snap(phrases[k][0].start - style.lead + style.phrase_max_lag))
            starts[k] = max(starts[k], rp.snap(starts[k - 1] + 1 / rp.FPS + TWO_FRAMES))
        for k, ph in enumerate(phrases):
            start = starts[k]
            for p in plan.punches:
                if ph[0].start >= p.end - PUNCH_EDGE:
                    start = max(start, p.end)
            nxt = starts[k + 1] if k + 1 < len(phrases) else None
            if nxt is not None and phrases[k + 1][0].start - ph[-1].end < style.phrase_hold_gap:
                end = nxt
            else:
                end = rp.snap(ph[-1].end + style.hold)
            end = min(max(end, rp.snap(start + style.phrase_min_s)), limit)
            lines = _layout(ph, lay) or [ph]
            out.append(Group(f"c{n:03d}", tuple(tuple(line) for line in lines), start, max(end, start + 1 / rp.FPS), shot.type, shot_i))
            n += 1
    if plan.punches:
        out += _punch_groups(plan, style)
    out.sort(key=lambda g: g.start)
    for i in range(len(out) - 1):          # two-frame gap before the next group
        a, b = out[i], out[i + 1]
        cap = rp.snap(b.start - TWO_FRAMES)
        if a.end > cap:
            out[i] = replace(a, end=max(cap, a.start + 1 / rp.FPS))
    return out


def _punch_groups(plan: Plan, style: CaptionStyle) -> list[Group]:
    """One one-word group per punch word, shown in turn from the moment it is spoken; the last stays until the end of the window."""
    out: list[Group] = []
    for pi, p in enumerate(plan.punches):
        shot_i = plan.shot_index(p.start)
        shot = plan.shots[shot_i]
        for k, w in enumerate(p.words):
            start = max(rp.snap(w.start - style.lead), p.start, shot.start)
            end = rp.snap(p.words[k + 1].start - style.lead) if k + 1 < len(p.words) else min(p.end, shot.end)
            out.append(Group(f"p{pi}{k}", ((w,),), start, max(end, start + 1 / rp.FPS), shot.type, shot_i, True))
    return out


def check_groups(groups: list[Group], plan: Plan, style: CaptionStyle = CaptionStyle()) -> list[str]:
    """Return problems: a group crossing a shot change, more words on a line than allowed (3, or the ads phrase limit over a
    split or the speaker), more than two lines, or groups closer than two frames."""
    problems: list[str] = []
    for g in groups:
        s = plan.shots[g.shot]
        if g.end > s.end + 1e-6 or g.start < s.start - 1e-6:
            problems.append(f"{g.id} «{g.text}» crosses the cut at {s.start}/{s.end}")
        per_line = 3
        if style.mode == "phrase" and g.shot > 0 and not g.punch and s.type != geo.SHOT_VISUAL:
            per_line = max(3, style.phrase_words_per_line)
        if any(len(line) > per_line for line in g.lines) or len(g.lines) > style.max_lines:
            problems.append(f"{g.id} «{g.text}» has more than {per_line} words on a line or more than {style.max_lines} lines")
    for a, b in zip(groups, groups[1:]):
        if b.start < a.end + TWO_FRAMES - 1e-3:
            problems.append(f"{a.id}/{b.id} are closer than two frames")
    return problems
