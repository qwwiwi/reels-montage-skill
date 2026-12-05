"""Ads pass 3 (Argon on pass 2: 7/6/6/6/7): captions as phrases, panels held longer, internal animations slow.

At x1.4 the canon flashes (1-3 words, word by word) changed every 200-300 ms and the speaker plates changed width with
every word. The ads override shows a phrase of 3-5 words at once, breaks on natural pauses, keeps it at least 1 s on
screen and fades the whole box in 0.12-0.15 s. The hook shot keeps the canon.
"""

import json
from pathlib import Path

import pytest

import build_composition as bc
import geometry as geo
import reel_captions as rc
import reel_plan as rp
import smooth
from conftest import make_words
from reel_config import load_config

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "ads" / "rhythm-ads-smooth.json"
PHRASE = rc.CaptionStyle(**json.loads(EXAMPLE.read_text(encoding="utf-8"))["captions"])   # the ads block as built
# x1.4 speech: a word every 0.25 s
SPEECH = ("сегодня расскажу как агенты помогают бизнесу и экономят часы каждый день мы автоматизируем рутину "
          "и отдаём агентам задачи которые раньше делали люди руками")


def _plan(words: list[rp.Word]) -> rp.Plan:
    raw = {"shots": [{"from": 0, "type": "split"}, {"from": 2.0, "type": "split"}, {"from": 5.0, "type": "speaker"}],
           "scenes": [{"shot": 0, "kind": "x10"}, {"shot": 1, "kind": "x10"}]}
    return rp.build_plan(raw, words, words[-1].end + 0.2)


def _on_screen_ok(g: rc.Group, plan: rp.Plan, groups: list[rc.Group]) -> bool:
    """At least 1 s on screen, unless the shot ends (a caption never crosses a cut)."""
    shot = plan.shots[g.shot]
    return g.end - g.start >= 1.0 - 1e-6 or abs(g.end - shot.end) < 0.1


def test_phrases_hold_three_to_five_words_for_at_least_a_second() -> None:
    words = make_words(SPEECH, step=0.25)
    plan = _plan(words)
    canon = [g for g in rc.build_groups(words, plan) if g.shot > 0]
    assert any(g.end - g.start < 1.0 for g in canon)              # the canon flashes are what Argon saw flicker
    groups = rc.build_groups(words, plan, PHRASE)
    body = [g for g in groups if g.shot > 0]
    assert body and rc.check_groups(groups, plan, PHRASE) == []
    assert rc.check_groups(groups, plan) != []                     # 4 words a line only under the ads phrase style
    for g in body:
        assert 3 <= len(g.words) <= 6, g.text                     # 5 by default, 6 only to rescue a flash at a cut
        assert _on_screen_ok(g, plan, groups), (g.text, g.start, g.end)
    for a, b in zip(groups, groups[1:]):                           # one message per frame
        assert b.start >= a.end + rc.TWO_FRAMES - 1e-3


def test_phrase_breaks_on_a_natural_pause_and_merges_short_tails() -> None:
    words = make_words("итак мы внедрили агентов, теперь клиенты ждут меньше", step=0.25, gap_after={3: 0.4})
    raw = {"shots": [{"from": 0, "type": "split"}, {"from": 0.2, "type": "split"}], "scenes": [{"shot": 0, "kind": "x10"}, {"shot": 1, "kind": "x10"}]}
    plan = rp.build_plan(raw, words, words[-1].end + 0.2)
    texts = [g.text for g in rc.build_groups(words, plan, PHRASE) if g.shot == 1]
    assert texts[0].endswith("агентов,")                            # the pause and the comma close the phrase
    assert all(len(t.split()) >= 3 for t in texts)                   # no 1-2 word tail left on its own


def test_hook_shot_keeps_the_canon_flashes() -> None:
    words = make_words(SPEECH, step=0.25)
    plan = _plan(words)
    canon = [(g.text, g.start, g.end) for g in rc.build_groups(words, plan) if g.shot == 0]
    phrase = [(g.text, g.start, g.end) for g in rc.build_groups(words, plan, PHRASE) if g.shot == 0]
    assert phrase == canon


def test_phrase_caption_shows_whole_with_one_short_fade_and_one_plate_per_line(tmp_path: Path) -> None:
    words = make_words(SPEECH, step=0.25)
    plan = _plan(words)
    g = next(g for g in rc.build_groups(words, plan, PHRASE) if g.shot_type == geo.SHOT_SPEAKER)
    path = tmp_path / "reel_config.json"
    path.write_text(json.dumps({"head": {"left": 100, "top": 400, "right": 900, "chin": 1300},
                                "captions": {"mode": "phrase"}}), encoding="utf-8")
    cfg = load_config(path)
    markup, lines = bc.caption_html(g, geo.CaptionSlot("above", "bottom", 300.0), None, plan, cfg)
    assert 'class="clip cap pl ph"' in markup                        # plate per line, not per word
    text = "\n".join(smooth.smooth_lines(lines))                     # the smoothing pass must not stretch the caption fade
    assert f'tl.fromTo("#{g.id}", {{opacity:0}}, {{opacity:1, duration:0.14' in text
    assert f'tl.to("#{g.id}", {{opacity:0, duration:0.14' in text
    assert "w00\", {opacity:0.55" not in text                        # no word-by-word fade
    css = bc.css(cfg)
    assert ".cap.pl.ph .ln" in css


def test_ads_config_turns_phrases_on_and_holds_panels_longer(tmp_path: Path) -> None:
    raw = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    base = {"head": {"left": 100, "top": 400, "right": 900, "chin": 1300}}
    path = tmp_path / "reel_config.json"
    path.write_text(json.dumps({**base, "rhythm": raw["rhythm"], "captions": raw["captions"]}), encoding="utf-8")
    cfg = load_config(path)
    assert cfg.captions.mode == "phrase" and 0.12 <= cfg.captions.phrase_fade <= 0.15 and cfg.captions.phrase_min_s >= 1.0
    assert cfg.rhythm.read_min_s >= 2.5 and cfg.rhythm.min_shot_s >= 2.5 and cfg.rhythm.anim_min_s >= 1.2
    assert cfg.rhythm.full_visual_min_s >= 3.0
    path.write_text(json.dumps({**base, "captions": {"mode": "karaoke"}}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_config(path)


def test_pass3_panel_floor_keeps_the_first_panel_up_longer() -> None:
    from reel_config import Rhythm
    from reel_plan import Scene
    import scenes
    from scene_base import SceneContext
    ads = Rhythm(**json.loads(EXAMPLE.read_text(encoding="utf-8"))["rhythm"])
    data = {"intro": {"text": "Про каких агентов", "at": 10.0},
            "items": [{"text": "Claude", "at": 10.5}, {"text": "Codex", "at": 11.0}, {"text": "Лучшие", "what": "Два лучших", "at": 12.0}]}
    built = scenes.build_scene(Scene(0, 0, "hc_services", "dark", 10.0, 14.0, data), False, SceneContext(rhythm=ads))
    # «Про каких агентов» now needs 2.5 s, so «Два лучших» at 12.0 s would cut it short: it only lights its row
    assert built.html.count('class="x-pn"') == 1 and built.reads == []


def test_calm_fills_ease_out_slowly() -> None:
    line = 'tl.fromTo("#b > i", {width:"0%"}, {width:"100%", duration:0.4, ease:"none"}, 2);'
    assert smooth.smooth_lines([line]) == [line.replace("duration:0.4", "duration:0.4")]   # canon: untouched length
    slow = smooth.smooth_lines([line], anim_min_s=1.2)[0]
    assert "duration:1.2" in slow and 'ease:"power2.out"' in slow


def test_a_full_screen_visual_shorter_than_three_seconds_is_refused() -> None:
    raw = json.loads(EXAMPLE.read_text(encoding="utf-8"))["rhythm"]
    from reel_config import Rhythm
    ads = Rhythm(**raw)
    shots = [rp.Shot(0, 2.5, geo.SHOT_SPLIT), rp.Shot(2.5, 5.0, geo.SHOT_VISUAL), rp.Shot(5.0, 9.0, geo.SHOT_SPLIT),
             rp.Shot(9.0, 12.5, geo.SHOT_VISUAL), rp.Shot(12.5, 16.0, geo.SHOT_SPLIT)]
    probs = rp.rhythm_problems(shots, None, ads)
    assert any("visual shot 2.50..5.00" in p for p in probs)
    assert not any("visual shot 9.00" in p for p in probs)
