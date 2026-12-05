"""Smoothness pass over the GSAP timeline of a reel (owner 02.12.2026).

The owner found the ads «too jerky: elements twitch too hard and too fast». Argon watched all five finals and gave one
recipe (``references/smooth-recipe.md``); the owner then moved the speed-up in front of the graphics (
cut -> x1.4 -> graphics on the sped-up video), so every duration here is what the viewer sees, nothing is compressed
afterwards.

``smooth_lines`` rewrites the tweens every scene builder writes, at one place (``build_composition``), so no scene can
slip past the recipe:

* springs (``back``, ``elastic``, ``bounce``) become ``power3.out`` – no overshoot;
* blur-ins lose the ``filter: blur`` – a card fades and slides, it does not smear;
* entries (``tl.from`` / ``tl.fromTo``) last at least ``ENTRY_S``, state changes (``tl.to``: colour, opacity, size)
  at least ``STATE_S``; continuous fills that were already longer keep their length;
* yoyo pulses (punch-scale, shake, squash, button push) are dropped: the state they flash is not a state;
* the typewriter (one character after another) becomes the whole line fading in over ``ENTRY_S``;
* the mouse pointer and its click rings are hidden (``POINTER_CSS``): the highlighted row does the pointing.

``tl.set`` lines (instant states, the hook solid at frame 0, the shot layout) are kept as they are, and so is a line
marked with ``KEEP`` (the ads' phrase captions fade in 0.12-0.15 s by design, Argon pass 2).

Ads pass 3 (Argon on pass 2: «прогресс-бар бежит», «ползунок пролетает»): with ``anim_min_s`` (``Rhythm.anim_min_s``) every
fill of a bar or slider (a ``width``/``left``/``x`` tween inside a card) lasts at least that long and lands with ease-out.
"""

from __future__ import annotations

import re

ENTRY_S = 0.4  # card / element entry: 350-450 ms in the recipe
STATE_S = 0.25  # colour, opacity or size change inside a card: 250-300 ms
EXIT_S = 0.25  # fade-out: 200-250 ms
EASE_IN = "power3.out"  # cubic ease-out: fast start, long soft landing, no overshoot
SPRING = re.compile(r'ease:"(?:back|elastic|bounce)[^"]*"')
BLUR = re.compile(r'\s*filter:"blur\([^)]*\)",?')
DURATION = re.compile(r"duration:(\d*\.?\d+)")
TYPEWRITER = re.compile(r'(tl\.to\("#[^"]+ \.ch", \{opacity:1, )duration:\.?0*\.?001, stagger:[\d.]+(\})')
CARET_CHAR = re.compile(r'tl\.set\("#(\w+?)c(\d+)", \{display:"inline"\}, ([\d.]+)\);')
# Hidden but laid out: the gate still measures their boxes. ``.tyc::after`` is the block caret of a caret-typed line: the
# line now shows whole at its first character, but the caret's own off-switch stays at the old end of typing, so a lime
# square sat after the finished line (rebuild of the ads, 02.12.2026: «Настроить файл▮», «БЕСПЛАТНО▮»).
KEEP = " // keep"  # a line the recipe leaves alone
FILL = re.compile(r'\{(?:width|left):"[\d.]+%"')
LINEAR = re.compile(r'ease:"(?:none|linear|power1\.inOut|sine\.inOut)"')
EASE_FILL = "power2.out"
POINTER_CSS = ".cur, .rip { opacity:0 !important; } .tyc::after { opacity:0 !important; }"


def _min_duration(line: str, floor: float) -> str:
    """Raise the first ``duration`` of the tween to ``floor`` seconds."""
    m = DURATION.search(line)
    if m is None or float(m.group(1)) >= floor:
        return line
    return f"{line[:m.start(1)]}{floor:g}{line[m.end(1):]}"


def smooth_line(line: str, anim_min_s: float = 0.0) -> str | None:
    """One GSAP line under the recipe; ``None`` drops it (a yoyo pulse). ``anim_min_s`` > 0: fills slow down (ads)."""
    if not line.startswith("tl.") or line.startswith("tl.set(") or line.endswith(KEEP):
        return line
    if "yoyo:true" in line:
        return None
    typed = TYPEWRITER.search(line)
    if typed:
        return TYPEWRITER.sub(rf'\g<1>duration:{ENTRY_S:g}, ease:"power1.out"\g<2>', line)
    out = SPRING.sub(f'ease:"{EASE_IN}"', line)
    out = BLUR.sub("", out).replace("{, ", "{").replace(", }", "}")
    if out.startswith(("tl.from(", "tl.fromTo(")):
        out = _min_duration(out, ENTRY_S)
        out = out.replace('ease:"power2.out"', f'ease:"{EASE_IN}"')
    elif out.startswith("tl.to("):
        out = _min_duration(out, EXIT_S if "opacity:0," in out else STATE_S)
    if anim_min_s > 0 and FILL.search(out):
        out = _min_duration(out, anim_min_s)
        out = LINEAR.sub(f'ease:"{EASE_FILL}"', out)
    return out


def _caret_starts(lines: list[str]) -> dict[str, str]:
    """First time of every caret-typed line (``SB.typed(caret=True)`` shows its characters one by one)."""
    first: dict[str, str] = {}
    for line in lines:
        m = CARET_CHAR.fullmatch(line)
        if m and m.group(2) == "0":
            first[m.group(1)] = m.group(3)
    return first


def smooth_lines(lines: list[str], anim_min_s: float = 0.0) -> list[str]:
    """The whole timeline under the recipe (order kept, dropped pulses removed); ``anim_min_s``: see ``smooth_line``.

    A caret-typed line shows all its characters at the time of its first one (no typewriter).
    """
    starts = _caret_starts(lines)
    out = []
    for line in lines:
        m = CARET_CHAR.fullmatch(line)
        if m and m.group(1) in starts:
            line = f'tl.set("#{m.group(1)}c{m.group(2)}", {{display:"inline"}}, {starts[m.group(1)]});'
        new = smooth_line(line, anim_min_s)
        if new is not None:
            out.append(new)
    return out
