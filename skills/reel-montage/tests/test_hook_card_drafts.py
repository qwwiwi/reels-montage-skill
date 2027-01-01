"""Static hook card: logo, headline and points, described in a JSON file given with --cards."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from PIL import Image

import hook_card_drafts as hc

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "hook-cards.example.json"
CHROME = Path(os.environ.get("CHROME_PATH", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"))
HAS_CHROME = CHROME.exists() and all(shutil.which(tool) for tool in ("node", "npm", "hyperframes"))


def _cards_file(tmp: Path, *cards: dict) -> Path:
    path = tmp / "cards.json"
    path.write_text(json.dumps({"cards": list(cards)}, ensure_ascii=False), encoding="utf-8")
    return path


def _card(**over: object) -> dict:
    hook = {"title": "Codex", "logos": ["codex"], "points": ["раз", "два", "три"], "bar": "Codex", "chip": "сегодня"}
    return {"reel": 1, "video": "clip.mp4", "base": 0.5, "hook": hook, **over}


# a card laid out from pieces of the frame: panels, moved rows, a logo that erases a glyph, a headline
PIECES_CARD = {
    "reel": 2, "video": "clip.mp4", "base": 3.9, "still": 0.7, "phase": 12,
    "panels": [[56, 432, 970, 332, "#12130B"]],
    "pieces": [{"x": 80, "y": 160, "w": 680, "h": 100, "to_x": 80, "to_y": 442}],
    "logos": [{"file": "codex", "x": 562, "y": 460, "size": 64, "erase": [562, 460, 64, 64]}],
    "overlay": [{"x": 104, "y": 632, "w": 136, "h": 50, "to_x": 166, "to_y": 806}],
    "headline": {"text": "Codex", "logo": "codex"},
}


def test_hook_lasts_until_the_split_scene_ends_and_is_capped() -> None:
    assert hc.hook_seconds("S" * 78 + "G" * 20) == 78 / 30
    assert hc.hook_seconds("S" * 64 + "FFF" + "S" * 30) == 64 / 30  # a full-face frame ends the hook too
    assert hc.hook_seconds("S" * 200) == hc.MAX_HOOK == 3.0
    assert hc.hook_seconds("GSSS") == 0.0


def test_the_example_file_loads_and_sits_right_under_the_safe_zone() -> None:
    cards = hc.load_cards(EXAMPLE)
    assert cards
    for c in cards:
        assert hc.layout_errors(c) == [], c.reel
        assert hc.card_top(c) == hc.CARD_TOP + hc.SHIFT == 276
        assert c.video.endswith(".mp4") and c.hook is not None and c.hook.logos


def test_layout_check_catches_a_broken_grid_and_a_low_card() -> None:
    card = hc.Card(9, 0.0, pieces=(hc.Piece(0, 120, 1080, 658, 0, 120 + 162),))  # v3 shift, phase 135
    errors = hc.layout_errors(card)
    assert any("safe zone" in e for e in errors) and any("grid" in e for e in errors)


def test_logos_are_shipped_names_or_files_next_to_the_json(tmp_path: Path) -> None:
    (tmp_path / "mine.png").write_bytes(b"x")
    hook = {"title": "T", "logos": ["claude", "mine.png"], "points": ["a", "b"], "bar": "B", "chip": "c"}
    (card,) = hc.load_cards(_cards_file(tmp_path, _card(hook=hook)))
    assert card.hook is not None and card.hook.logos == (hc.CLAUDE, tmp_path / "mine.png")
    assert card.hook.points == ("a", "b") and hc.layout_errors(card) == []


@pytest.mark.parametrize(("over", "message"), [
    ({"basse": 1}, "unknown key"),
    ({"base": "0.5"}, "base"),
    ({"video": ""}, "video"),
    ({"hook": {"title": "T"}}, "hook"),
])
def test_a_mistake_in_the_file_is_named(tmp_path: Path, over: dict, message: str) -> None:
    with pytest.raises(SystemExit, match=message):
        hc.load_cards(_cards_file(tmp_path, _card(**over)))


def test_missing_logo_is_a_layout_error(tmp_path: Path) -> None:
    hook = {"title": "T", "logos": ["nope.png"], "points": ["a", "b"], "bar": "B", "chip": "c"}
    (card,) = hc.load_cards(_cards_file(tmp_path, _card(hook=hook)))
    assert any("missing" in e for e in hc.layout_errors(card))


def test_the_final_is_named_after_the_video_of_the_card(tmp_path: Path) -> None:
    (card,) = hc.load_cards(_cards_file(tmp_path, _card(video="takes/my reel.mp4")))
    assert hc.final_name(card) == "my reel-final.mp4"


def test_hook_items_follow_the_example_and_leave_no_wide_gap() -> None:
    for n in (2, 3, 4):
        hook = hc.Hook("Codex", (hc.CODEX,), tuple(f"p{i}" for i in range(n)), "Codex", "за вечер")
        items = hc.hook_items(hook)
        assert [it["kind"] for it in items] == ["card"] + ["row"] * n + ["bar"]
        card, rows, bar = items[0], items[1:-1], items[-1]
        assert card["y"] == 276 and card["font"] == 84 and bar["y"] == 774
        edges = [card["y"] + card["h"]]
        for r in rows:
            edges += [r["cy"] - r["d"] // 2, r["cy"] + r["d"] // 2]
        edges.append(bar["y"])
        gaps = [b - a for a, b in zip(edges[::2], edges[1::2])]
        assert all(0 < g < 80 for g in gaps), (n, gaps)
        if n == 3:
            assert [r["cy"] for r in rows] == [492, 591, 690]  # the example's rows


def test_layer_items_paint_in_order(tmp_path: Path) -> None:
    pieces, drawn = hc.load_cards(_cards_file(tmp_path, PIECES_CARD, _card()))
    kinds = [it["kind"] for it in hc.layer_items(pieces)]
    assert kinds[0] == "rect"  # the panel under the moved rows
    assert kinds.count("logo") == 1 and kinds[-1] == "card"
    kinds = [it["kind"] for it in hc.layer_items(drawn)]
    assert kinds[0] == "card" and kinds[-1] == "piece"  # the seam strip of the frame stays on top
    g = hc.patch_graph(hc.Card(9, 0.6, (hc.Patch(380, 200, 90, 110, 0.0),)))
    assert "[1:v]crop=90:110:380:200[p1]" in g and "[b0][p1]overlay=380:200[b1]" in g and g.endswith("[top]")


def test_colour_chunks_are_stripped(tmp_path) -> None:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return len(data).to_bytes(4, "big") + kind + data + b"\0\0\0\0"

    png = tmp_path / "x.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", b"h" * 13) + chunk(b"gAMA", b"g" * 4)
                    + chunk(b"cICP", b"c" * 4) + chunk(b"IDAT", b"d") + chunk(b"IEND", b""))
    hc.strip_colour_chunks(png)
    data = png.read_bytes()
    assert b"gAMA" not in data and b"cICP" not in data and b"IHDR" in data and b"IDAT" in data


def test_final_puts_the_hook_on_the_sped_up_reel_and_never_speeds_it_again() -> None:
    # the cut is sped up before the graphics; the final adds the hook and loudness only
    graph = hc.final_video_graph(2.6)
    assert "enable='lt(t,2.600)'" in graph and "shortest=1" in graph  # hook only over its seconds, reel length kept
    assert "setpts" not in graph  # finished graphics are never sped up
    measured = {"input_i": "-20.1", "input_tp": "-3.2", "input_lra": "5.0", "input_thresh": "-30.4",
                "target_offset": "0.3"}
    chain = hc.final_audio_filter(measured)
    assert chain.startswith("loudnorm=I=-14:") and "atempo" not in chain  # the audio is already sped up
    assert "measured_I=-20.1" in chain and "linear=true" in chain
    assert "linear" not in hc.final_audio_filter(None)  # the measuring pass
    assert hc.ENCODE_TP < hc.TARGET_TP  # headroom for the AAC encode: the file must stay at or under -1 dBTP


def test_parse_loudnorm_takes_the_last_block() -> None:
    stderr = '{"input_i" : "-30.0"}\n[Parsed_loudnorm_1]\n{\n"input_i" : "-14.02",\n"input_tp" : "-1.44"\n}\nsize=N/A'
    assert hc.parse_loudnorm(stderr) == {"input_i": "-14.02", "input_tp": "-1.44"}


@pytest.mark.parametrize("videos", [("a/clip.mp4", "b/clip.mp4"), ("Clip.mp4", "clip.mov")])
def test_two_cards_never_write_the_same_final(tmp_path: Path, videos: tuple[str, str]) -> None:
    path = _cards_file(tmp_path, *[_card(reel=i + 1, video=v) for i, v in enumerate(videos)])
    for video in videos:
        (tmp_path / video).parent.mkdir(exist_ok=True)
        (tmp_path / video).write_bytes(b"x")
    with pytest.raises(SystemExit, match="clip-final.mp4"):
        hc.main(["--cards", str(path), "--input", str(tmp_path), "--out", str(tmp_path / "out"), "--final"])
    assert not (tmp_path / "out").exists()  # refused before anything was rendered
    assert len(hc.load_cards(path)) == 2  # two drafts of one video are fine: they are named by the card number


@pytest.mark.parametrize(("video", "final"), [("clip-final.mp4", True), ("hook-draft-1.mp4", False)])
def test_no_output_overwrites_a_source_video(tmp_path: Path, video: str, final: bool) -> None:
    # the output folder is the input folder: the card of one reel would write over the video of another
    (tmp_path / "clip.mp4").write_bytes(b"one")
    (tmp_path / video).write_bytes(b"two")
    path = _cards_file(tmp_path, _card(), _card(reel=2, video=video))
    argv = ["--cards", str(path), "--input", str(tmp_path), "--out", str(tmp_path)] + (["--final"] if final else [])
    with pytest.raises(SystemExit, match="перезапиш"):
        hc.main(argv)
    assert (tmp_path / video).read_bytes() == b"two"


@pytest.mark.parametrize("colour", ['red"><img src=x>', "#000;x:url(y)", "#FFF", "black"])
def test_a_panel_colour_is_rrggbb_only(tmp_path: Path, colour: str) -> None:
    panels = [[0, 0, 10, 10, colour]]
    with pytest.raises(SystemExit, match="#RRGGBB"):
        hc.load_cards(_cards_file(tmp_path, _card(panels=panels)))


def test_the_page_itself_refuses_a_colour_that_is_not_rrggbb(tmp_path: Path) -> None:
    spec = tmp_path / "layer.json"
    # no browser is needed: the colour is checked before Chrome starts (the missing src file is never read)
    spec.write_text(json.dumps({"src": "x.png", "tile": "x.png", "phase": 0, "items": [
        {"kind": "rect", "x": 0, "y": 0, "w": 1, "h": 1, "color": 'red"><b>'}]}), encoding="utf-8")
    done = subprocess.run(["node", str(hc.SCRIPTS / "hook_card_layer.mjs"), str(spec), str(tmp_path / "o.png")],
                          capture_output=True, text=True, check=False)
    assert done.returncode == 2 and "#RRGGBB" in done.stderr, done.stderr


def test_a_card_with_nothing_to_draw_is_named(tmp_path: Path) -> None:
    empty = {"reel": 1, "video": "clip.mp4", "base": 0.5}
    with pytest.raises(SystemExit, match="hook, headline"):
        hc.load_cards(_cards_file(tmp_path, empty))


@pytest.mark.skipif(not HAS_CHROME, reason="needs node, the global HyperFrames install and Chrome")
def test_the_panel_colour_reaches_the_rendered_layer(tmp_path: Path) -> None:
    Image.new("RGB", (1080, 960), (0, 0, 0)).save(tmp_path / "src.png")
    spec = tmp_path / "layer.json"
    spec.write_text(json.dumps({"src": str(tmp_path / "src.png"), "tile": str(tmp_path / "src.png"), "phase": 0,
                                "items": [{"kind": "rect", "x": 0, "y": 0, "w": 100, "h": 100, "color": "#C81E1E"}]}),
                    encoding="utf-8")
    subprocess.run(["node", str(hc.SCRIPTS / "hook_card_layer.mjs"), str(spec), str(tmp_path / "o.png")], check=True,
                   capture_output=True, text=True)
    assert Image.open(tmp_path / "o.png").convert("RGB").getpixel((50, 50)) == (200, 30, 30)


def _split_clip(path: Path) -> Path:
    """5 s split reel: dark top, grey speaker half that turns white at 2.8 s."""
    half = "drawbox=y=960:w=iw:h=960:t=fill:color="
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    f"color=c=black:s=1080x1920:r=30:d=5,{half}gray,{half}white:enable='gte(t,2.8)'",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=5", "-pix_fmt", "yuv420p", "-preset",
                    "ultrafast", str(path)], check=True)
    return path


def _fake_layer(seen: list) -> object:
    def render(card: object, src: Path, work: Path, png: Path) -> None:
        seen.append(card)
        Image.new("RGB", (1080, 960), (255, 0, 0)).save(png)

    return render


def test_a_draft_keeps_the_timeline_of_the_sped_up_reel(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src = _split_clip(tmp_path / "reel.mp4")
    monkeypatch.setattr(hc, "render_layer", _fake_layer([]))
    (card,) = hc.load_cards(_cards_file(tmp_path, _card(video="reel.mp4", base=2.0, still=2.5)))
    hc.make_draft(card, src, tmp_path, tmp_path, False)
    still = Image.open(tmp_path / "hook-draft-1.png").convert("RGB")
    top, bottom = still.getpixel((540, 480)), still.getpixel((540, 1440))
    assert top[0] > 200 and top[1] < 60  # the hook is on
    assert 90 < bottom[0] < 180  # second 2.5 of the draft is second 2.5 of the reel: nothing is sped up


def test_the_final_takes_card_times_as_they_are(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src = _split_clip(tmp_path / "reel.mp4")
    seen: list = []
    monkeypatch.setattr(hc, "render_layer", _fake_layer(seen))
    patches = [{"x": 0, "y": 0, "w": 10, "h": 10, "t": 1.5}]
    (card,) = hc.load_cards(_cards_file(tmp_path, _card(video="reel.mp4", base=2.0, patches=patches)))
    hc.make_final(card, src, tmp_path, tmp_path)
    assert (seen[0].base, seen[0].patches[0].t) == (2.0, 1.5)  # one timeline for drafts and final, no /1.4
