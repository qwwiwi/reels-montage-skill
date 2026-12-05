"""Ads smoothness override (owner 02.12.2026): rhythm in the config, soft transitions, calm scenes."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

import build_composition as bc
import geometry as geo
import hook_card_drafts as hc
import postrender_check as prc
import reel_plan as rp
import scenes
from reel_config import Rhythm, load_config
from reel_plan import Scene, Shot
from scene_base import SceneContext

ADS = Rhythm(profile="ads-smooth", max_run_s=16.0, speaker_min_s=2.5, speaker_max_s=8.0, check_shares=False,
             max_static_s=5.0, min_shot_s=2.5, transition_s=0.38, calm_scenes=True, read_min_s=2.5, anim_min_s=1.2,
             full_visual_min_s=3.0)  # pass 3 (Argon on pass 2): shots and panels >= 2.5 s, slow fills, no visual < 3 s
PASS2 = replace(ADS, read_min_s=1.5)   # the pass-2 reading floor; pass 3 holds panels >= 2.5 s (test_ads_phrases)
EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "ads" / "rhythm-ads-smooth.json"


def test_canon_stays_the_default_and_the_override_relaxes_it() -> None:
    shots = [Shot(0, 1.8, geo.SHOT_SPLIT), Shot(1.8, 8.0, geo.SHOT_SPLIT), Shot(8.0, 9.4, geo.SHOT_SPEAKER),
             Shot(9.4, 12.0, geo.SHOT_VISUAL), Shot(12.0, 15.0, geo.SHOT_SPEAKER), Shot(15.0, 18.0, geo.SHOT_SPLIT)]
    canon = rp.rhythm_problems(shots)
    assert any("run" in p for p in canon)                          # 8 s of split breaks canon 2
    ads = rp.rhythm_problems(shots, None, ADS)
    assert not any("run" in p or "% of the reel" in p for p in ads)   # run 12 s, shares off
    assert any("speaker shot 8.00..9.40" in p for p in ads)          # a 1.4 s breath is too short for the ads
    short = [Shot(0, 2.0, geo.SHOT_SPLIT), Shot(2.0, 3.3, geo.SHOT_VISUAL), Shot(3.3, 8.0, geo.SHOT_SPLIT)]
    assert any("merge it into a neighbour" in p for p in rp.rhythm_problems(short, None, ADS))


def test_config_reads_the_rhythm_block_and_refuses_nonsense(tmp_path: Path) -> None:
    base = {"head": {"left": 100, "top": 400, "right": 900, "chin": 1300}}
    path = tmp_path / "reel_config.json"
    path.write_text(json.dumps(base), encoding="utf-8")
    assert load_config(path).rhythm == Rhythm()
    override = json.loads(EXAMPLE.read_text(encoding="utf-8"))["rhythm"]
    path.write_text(json.dumps({**base, "rhythm": override}), encoding="utf-8")
    assert load_config(path).rhythm == ADS
    for bad in ({"max_run_s": -1}, {"transition_s": 2.0}, {"speaker_min_s": 5, "speaker_max_s": 3}, {"calm_scenes": "yes"}, {"nope": 1}):
        path.write_text(json.dumps({**base, "rhythm": bad}), encoding="utf-8")
        with pytest.raises(ValueError):
            load_config(path)


def test_transitions_wipe_the_speaker_and_dissolve_the_scenes() -> None:
    shots = (Shot(0, 2, geo.SHOT_SPLIT), Shot(2, 5, geo.SHOT_SPEAKER), Shot(5, 8, geo.SHOT_SPLIT), Shot(8, 11, geo.SHOT_VISUAL))
    lines, tails, windows = bc.transition_lines(shots, {0: "s0", 2: "s1", 3: "s2"}, 0.38, "SPLIT", "FULL")
    text = "\n".join(lines)
    assert windows == [(2, 2.38), (5, 5.38), (8, 8.38)]
    assert tails == {"s0": 0.38, "s1": 0.38}
    assert 'tl.to("#s0", {opacity:0, duration:0.38' in text                       # split -> speaker: the scene fades out
    assert 'tl.fromTo("#vbase", {SPLIT}, {FULL, duration:0.38' in text             # ... while the speaker slides up
    assert 'tl.fromTo("#vbase", {FULL}, {SPLIT, duration:0.38' in text             # speaker -> split: slides down
    assert 'tl.fromTo("#s2", {opacity:0}' in text                                  # the visual dissolves in over the split
    assert 'tl.to("#s1", {opacity:0' not in text                                   # ... which waits under it, solid
    _, tails, _ = bc.transition_lines(shots, {0: "s0", 2: "s1", 3: "s2"}, 0.38, "SPLIT", "FULL", frozenset({"s0"}))
    assert "s0" not in tails                                                       # the hook leaves under its own layer


def test_postcheck_does_not_judge_frames_inside_a_transition() -> None:
    shots = [{"start": 0.0, "end": 2.0, "type": "split"}, {"start": 2.0, "end": 5.0, "type": "speaker"}]
    assert prc.expected_type(shots, 2.3) == "speaker"
    assert prc.expected_type(shots, 2.3, [[2.0, 2.38]]) is None
    assert prc.expected_type(shots, 3.0, [[2.0, 2.38]]) == "speaker"


def _services(data: dict, calm: bool, start: float = 10.0, end: float = 14.0, rhythm: Rhythm | None = None):
    sc = Scene(0, 0, "hc_services", "dark", start, end, data)
    return scenes.build_scene(sc, False, SceneContext(rhythm=rhythm or (PASS2 if calm else Rhythm())))


ITEMS = {"intro": {"text": "Про каких агентов", "at": 10.0},
         "items": [{"text": "Claude", "at": 10.5}, {"text": "Codex", "at": 11.0}, {"text": "Лучшие", "what": "Два лучших инструмента", "at": 12.0}]}


def test_calm_list_has_no_dark_inversion_and_no_big_numbers() -> None:
    loud, calm = _services(ITEMS, calm=False), _services(ITEMS, calm=True)
    assert 'class="x-num"' in loud.html and 'backgroundColor:"#24251E"' in "\n".join(loud.gsap)
    assert 'class="x-num"' not in calm.html
    assert 'backgroundColor:"#24251E"' not in "\n".join(calm.gsap)                # paper stays paper


def test_calm_panels_hold_until_read() -> None:
    calm = _services(ITEMS, calm=True)
    # «Про каких агентов» (3 words: 1.5 s) is not read when «Claude» comes at 10.5 s: Claude and Codex only light their rows,
    # «Два лучших инструмента» replaces the intro at 12.0 s and holds 2 s to the end
    assert calm.html.count('class="x-pn"') == 2
    assert calm.reads == []
    short = _services(ITEMS, calm=True, end=12.6)
    assert short.html.count('class="x-pn"') == 1 and short.reads == []
    tiny = _services({"intro": {"text": "Один два три четыре пять", "at": 10.0}, "items": [{"text": "Строка", "what": "", "at": 10.2}]},
                     calm=True, end=11.0)
    assert tiny.reads and "reading needs" in tiny.reads[0]


def test_hook_layer_dissolves_with_the_transition() -> None:
    assert "fade" not in hc.final_video_graph(2.6)
    graph = hc.final_video_graph(1.8, 0.38)
    assert "fade=t=out:st=1.800:d=0.380:alpha=1" in graph and "lt(t,2.180)" in graph
