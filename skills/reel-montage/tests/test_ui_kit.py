"""html-components as the visual system of a reel: stylesheet adaptation, the config folder, the hc_* scene kinds."""

import json
import re
from pathlib import Path

import pytest

import scenes
import ui_kit
from reel_config import load_config
from reel_plan import Scene
from scene_base import SceneContext, lint_fonts

SAMPLE = """
/* tokens */
.hc-x-root{--lime:#D4FF00}
.hc-x-root .eyebrow{font:600 11px/1.2 var(--mono);letter-spacing:.06em}
.hc-x-root .card{border:1px solid var(--line);border-radius:18px;padding:24px;box-shadow:0 14px 40px rgba(10,10,10,.06)}
.hc-x .list label .mono{font-size:11px;color:var(--muted)}
.hc-x .t{font-size:17px;margin:-8px 0 0 -8px;opacity:.5}
.hc-x .big{font-size:clamp(52px,11vw,104px)}
@media(max-width:640px){.hc-x .wl{grid-template-columns:1fr}.hc-x .inp{min-width:0}}
"""


def test_adapt_css_scales_lengths_and_keeps_numbers_in_declarations() -> None:
    css = ui_kit.adapt_css(SAMPLE, 2.0)
    assert "border-radius:36px" in css and "padding:48px" in css and "0 28px 80px" in css
    assert "margin:-16px 0 0 -16px" in css          # negative lengths scale too
    assert "opacity:.5" in css and "letter-spacing:.06em" in css
    assert "clamp(104px,11vw,208px)" in css


def test_adapt_css_drops_media_and_renames_foreign_classes() -> None:
    css = ui_kit.adapt_css(SAMPLE)
    assert "@media" not in css and "grid-template-columns:1fr" not in css
    assert ".hc-x-root .x-card" in css and ".x-list label .x-mono" in css
    assert not re.search(r"\.card\b", css.replace(".x-card", ""))


def test_adapt_css_lifts_type_to_the_reel_floors() -> None:
    css = ui_kit.adapt_css(SAMPLE)
    assert "font:600 40px/1.2 var(--mono)" in css           # monospace floor
    assert ".x-mono{font-size:40px" in css
    assert ".x-t{font-size:37.4px" in css                     # 17 px x 2.2
    assert lint_fonts(css) == []


def test_component_css_reads_the_kit_and_refuses_unknown_ids(tmp_path: Path) -> None:
    comp = tmp_path / "components" / "kpi"
    comp.mkdir(parents=True)
    (comp / "big-delta.html").write_text("<!-- h -->\n<style>.hc-kpi-big-delta .bar{height:10px}</style>\n<div></div>", encoding="utf-8")
    assert ".hc-kpi-big-delta .x-bar{height:22px}" in ui_kit.component_css(tmp_path, "kpi-big-delta")
    with pytest.raises(ValueError):
        ui_kit.component_css(tmp_path, "kpi-missing")
    with pytest.raises(ValueError):
        ui_kit.component_css(tmp_path, "../etc")


def test_config_ui_kit_must_be_a_kit_folder_inside_the_reel(tmp_path: Path) -> None:
    (tmp_path / "kit" / "components").mkdir(parents=True)
    cfg = tmp_path / "reel_config.json"
    cfg.write_text(json.dumps({"head": {"left": 1, "top": 2, "right": 3, "chin": 4}, "ui_kit": "kit"}), encoding="utf-8")
    assert load_config(cfg).ui_kit == (tmp_path / "kit").resolve()
    cfg.write_text(json.dumps({"head": {"left": 1, "top": 2, "right": 3, "chin": 4}, "ui_kit": ".."}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_config(cfg)


KIT = Path(__file__).resolve().parents[3] / "in" / "html-components"


@pytest.mark.parametrize("kind", sorted(k for k in scenes.BUILDERS if k.startswith("hc_")))
def test_hc_scene_kinds_name_their_component_and_change_state(kind: str) -> None:
    data = scenes.HC_EXAMPLES[kind]
    sc = Scene(0, 0, kind, "dark", 10.0, 14.0, dict(data))
    built = scenes.build_scene(sc, data.get("_full", False), SceneContext())
    assert built.components, f"{kind} uses no html-components block"
    assert all(re.fullmatch(r"[a-z]+-[a-z0-9-]+", c) for c in built.components)
    gaps = [b - a for a, b in zip(sorted({10.0, 14.0, *built.states}), sorted({10.0, 14.0, *built.states})[1:])]
    assert max(gaps) <= 1.5 + 1e-6
    assert lint_fonts(built.html) == []
    if KIT.is_dir():
        for cid in built.components:
            assert lint_fonts(ui_kit.component_css(KIT, cid)) == []


# ---- review fixes of PR #9 ------------------------------------------------------------------

def _hex_rgb(h: str) -> tuple[int, ...]:
    return tuple(int(h[k:k + 2], 16) for k in (1, 3, 5))


def _build(kind: str, data: dict, start: float = 10.0, end: float = 14.0):
    sc = Scene(0, 0, kind, "dark", start, end, dict(data))
    return scenes.build_scene(sc, data.get("_full", False), SceneContext())


def test_hc_services_deselected_row_gets_its_number_back_from_lime() -> None:
    from prerender_gate import contrast_ratio
    from scenes_hc import LIME, PAPER
    data = {"items": [{"text": "Реклама", "at": 10.5}, {"text": "Бухгалтерия", "at": 11.5}, {"text": "Финансы", "at": 12.6}]}
    built = _build("hc_services", data)
    nums = re.findall(r'<label id="(\w+)"[^>]*><span id="(\w+)" class="x-mono"', built.html)
    assert len(nums) == 3
    for _, mid in nums[:-1]:                 # rows deselected by the next switch
        colours = re.findall(rf'tl\.to\("#{mid}", \{{color:"(#[0-9A-Fa-f]{{6}})"', "\n".join(built.gsap))
        assert colours[0] == LIME
        assert colours[-1] != LIME
        assert contrast_ratio(_hex_rgb(colours[-1]), _hex_rgb(PAPER)) >= 4.5


def test_hc_meter_does_not_pulse_the_marker_before_it_pops() -> None:
    data = {"_full": True, "eyebrow": "Проекты", "title": "Больше", "mark": {"text": "маржи", "at": 13.0},
            "meters": [{"label": "Клиенты", "text": "больше", "pct": 80, "at": 13.4}]}
    built = _build("hc_meter", data, 10.0, 15.0)
    mark = re.search(r'<mark id="(\w+)"', built.html).group(1)
    early = [ln for ln in built.gsap if f'"#{mark}"' in ln and float(ln.rsplit(",", 1)[1].strip(" );")) < 13.0]
    assert early == [], early
    gaps = [b - a for a, b in zip(sorted({10.0, 15.0, *built.states}), sorted({10.0, 15.0, *built.states})[1:])]
    assert max(gaps) <= 1.5 + 1e-6


def _value_shown_at(gsap: list[str], k: int) -> float:
    line = next(ln for ln in gsap if re.search(rf'tl\.set\("#\w+v{k}", \{{opacity:1\}}', ln))
    return float(line.rsplit(",", 1)[1].strip(" );"))


def test_counters_land_on_the_final_value_at_the_end_time() -> None:
    event = _build("hc_event", scenes.HC_EXAMPLES["hc_event"])           # 18:59 -> 19:00, count 11.0 .. 11.4
    assert _value_shown_at(event.gsap, 1) == pytest.approx(11.4)
    delta = _build("hc_delta", scenes.HC_EXAMPLES["hc_delta"])           # ×1 ×5 ×10, count 10.5 .. 11.5
    assert _value_shown_at(delta.gsap, 1) == pytest.approx(10.5)
    assert _value_shown_at(delta.gsap, 2) == pytest.approx(11.5)


def test_kit_files_behind_nested_symlinks_out_of_the_kit_are_refused(tmp_path: Path) -> None:
    kit, outside = tmp_path / "reel" / "kit", tmp_path / "outside"
    (outside / "kpi").mkdir(parents=True)
    (outside / "kpi" / "big-delta.html").write_text("<style>.hc-kpi-big-delta .bar{height:10px}</style>", encoding="utf-8")
    (kit / "components").mkdir(parents=True)
    (kit / "components" / "kpi").symlink_to(outside / "kpi", target_is_directory=True)
    with pytest.raises(ValueError):
        ui_kit.component_css(kit, "kpi-big-delta")
    (kit / "fonts").mkdir()
    for file in ui_kit.FONT_FILES.values():
        (outside / file).write_bytes(b"wOF2")
        (kit / "fonts" / file).symlink_to(outside / file)
    with pytest.raises(ValueError):
        ui_kit.font_files(kit)


def test_kit_files_behind_symlinks_inside_the_kit_are_accepted(tmp_path: Path) -> None:
    kit = tmp_path / "kit"
    (kit / "real" / "kpi").mkdir(parents=True)
    (kit / "real" / "kpi" / "big-delta.html").write_text("<style>.hc-kpi-big-delta .bar{height:10px}</style>", encoding="utf-8")
    (kit / "components").mkdir()
    (kit / "components" / "kpi").symlink_to(kit / "real" / "kpi", target_is_directory=True)
    assert ".x-bar{height:22px}" in ui_kit.component_css(kit, "kpi-big-delta")


def test_kit_latin_font_faces_cover_the_combining_marks_of_inter_tight(tmp_path: Path) -> None:
    import build_composition
    (tmp_path / "kit" / "components").mkdir(parents=True)
    cfg_path = tmp_path / "reel_config.json"
    cfg_path.write_text(json.dumps({"head": {"left": 1, "top": 2, "right": 3, "chin": 4}, "ui_kit": "kit"}), encoding="utf-8")
    page = build_composition.css(load_config(cfg_path))
    faces = re.findall(r"src:url\('assets/fonts/(inter|jbm)-lat\.woff2'\)[^}]*unicode-range:([^;]+);", page)
    assert len(faces) == 2
    for _, rng in faces:
        for cp in ("U+0304", "U+0308", "U+0329"):
            assert cp in rng.split(","), (cp, rng)


def _panels_shown(gsap: list[str], ids: list[str], t: float) -> list[str]:
    """Panels whose last ``tl.set`` opacity at or before ``t`` is 1 (all start hidden by inline opacity:0)."""
    shown = []
    for pid in ids:
        sets = [(float(m.group(2)), m.group(1)) for ln in gsap
                if (m := re.match(rf'tl\.set\("#{pid}", \{{opacity:(\d)\}}, ([0-9.]+)\);', ln))]
        last = [v for at, v in sorted(sets) if at <= t]
        if last and last[-1] == "1":
            shown.append(pid)
    return shown


def test_hc_services_shows_one_panel_when_a_later_row_is_named_first() -> None:
    # reel 3 of the ad: «задача» (row 3) was anchored before «команда» (row 2), both panels stayed on screen
    data = {"items": [{"text": "Процесс", "what": "Каждый процесс", "at": 10.3},
                      {"text": "Команда", "what": "Каждая команда", "at": 11.6},
                      {"text": "Задача", "what": "Каждая задача", "at": 11.0}]}
    built = _build("hc_services", data)
    ids = re.findall(r'<div id="(\w+)" class="x-pn"', built.html)
    assert len(ids) == 3
    for t in (10.4, 11.1, 11.7, 13.9):
        assert len(_panels_shown(built.gsap, ids, t)) == 1, t


def test_hc_cta_placeholder_goes_at_once_when_the_code_word_comes() -> None:
    # a 0.05 s fade became 0.25 s under smooth.py and overlapped the code word fading in
    # (ads rebuild 02.12.2026, reel 2 at 39.26 s: «Регистрация на эфиры» under «БЕСПЛАТНО»)
    import smooth

    data = dict(scenes.HC_EXAMPLES["hc_cta"])
    built = _build("hc_cta", data)
    ph = re.search(r'id="(\w+)"[^>]*>[^<]*</span>', built.html)
    assert ph is not None
    lines = smooth.smooth_lines(built.gsap)
    fades = [ln for ln in lines if re.match(r'tl\.to\("#\w+ph\w*", \{opacity:0', ln)]
    sets = [ln for ln in lines if re.match(r'tl\.set\("#\w+ph\w*", \{opacity:0\}', ln)]
    assert not fades and len(sets) == 1
