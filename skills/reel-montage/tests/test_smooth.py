"""Smoothness recipe of 02.12.2026: the GSAP pass and the built page."""

import re
from pathlib import Path

import smooth
from conftest import build_example


def test_spring_becomes_cubic_out_and_entry_is_long_enough() -> None:
    line = 'tl.from("#a", {scale:0, rotation:0, opacity:0, duration:.3, ease:"back.out(2.6)"}, 1.2);'
    assert smooth.smooth_line(line) == 'tl.from("#a", {scale:0, rotation:0, opacity:0, duration:0.4, ease:"power3.out"}, 1.2);'


def test_blur_in_loses_the_blur() -> None:
    line = 'tl.from("#a", {opacity:0, y:24, filter:"blur(12px)", duration:.26, ease:"power2.out"}, 2);'
    assert smooth.smooth_line(line) == 'tl.from("#a", {opacity:0, y:24, duration:0.4, ease:"power3.out"}, 2);'
    first = 'tl.from("#b", {filter:"blur(6px)", scale:.96, duration:.2, ease:"power2.out"}, 0);'
    assert "blur" not in smooth.smooth_line(first)


def test_state_change_and_fade_out_floors() -> None:
    colour = 'tl.to("#r", {backgroundColor:"#000", color:"#fff", duration:.16}, 3);'
    assert "duration:0.25" in smooth.smooth_line(colour)
    fade = 'tl.to("#r", {opacity:0, duration:.05}, 3);'
    assert "duration:0.25" in smooth.smooth_line(fade)
    long_fill = 'tl.fromTo("#bar", {width:"0%"}, {width:"100%", duration:1.8, ease:"power1.inOut"}, 4);'
    assert smooth.smooth_line(long_fill) == long_fill


def test_yoyo_pulses_are_dropped_and_sets_kept() -> None:
    shake = 'tl.to("#win", {x:10, duration:.05, yoyo:true, repeat:5}, 2);'
    punch = 'tl.to("#b", {scale:1.04, duration:.16, yoyo:true, repeat:1}, 2);'
    keep = 'tl.set("#vbase", {y:0, clipPath:"inset(0px 0px 0px 0px)"}, 0);'
    assert smooth.smooth_lines([shake, keep, punch]) == [keep]


def test_typewriter_becomes_a_line_fade() -> None:
    line = 'tl.to("#s1ty2 .ch", {opacity:1, duration:.001, stagger:0.056}, 5.1);'
    assert smooth.smooth_line(line) == 'tl.to("#s1ty2 .ch", {opacity:1, duration:0.4, ease:"power1.out"}, 5.1);'


def test_caret_typing_shows_the_whole_line_at_its_first_character() -> None:
    lines = [f'tl.set("#s2ty1c{k}", {{display:"inline"}}, {5 + k * 0.1:.1f});' for k in range(3)]
    assert smooth.smooth_lines(lines) == [f'tl.set("#s2ty1c{k}", {{display:"inline"}}, 5.0);' for k in range(3)]


def test_built_page_follows_the_recipe(tmp_path: Path) -> None:
    build_example(tmp_path)
    page = (tmp_path / "reel" / "index.html").read_text(encoding="utf-8")
    script = page.split("gsap.timeline", 1)[1]
    assert "back.out" not in script and "yoyo:true" not in script and "blur(" not in script
    assert smooth.POINTER_CSS in page
    for m in re.finditer(r'tl\.from(?:To)?\(.*?duration:([\d.]+)', script):
        assert float(m.group(1)) >= smooth.ENTRY_S, m.group(0)


def test_block_caret_of_a_typed_line_is_hidden() -> None:
    # the caret's off-switch stays at the old end of typing (``--cr:0`` at end + hold), so after the line shows whole
    # a lime square stood after it for the length of the typing (ads rebuild 02.12.2026, reel 2 «Настроить файл▮»)
    rules = {k.strip(): v for k, v in re.findall(r"([^{}]+?)\s*\{([^}]*)\}", smooth.POINTER_CSS)}
    assert "opacity:0 !important" in rules[".tyc::after"]
