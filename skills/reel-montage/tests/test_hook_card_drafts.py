"""Static hook v5/v6: logo, headline and points like the owner's example (owner 02.12.2026).

v6: concrete points (three per hook, exact owner texts) and the Codex logo of reel 4 back in point 1 and the bar.
"""

import hook_card_drafts as hc


def test_hook_lasts_until_the_split_scene_ends_and_is_capped() -> None:
    assert hc.hook_seconds("S" * 78 + "G" * 20) == 78 / 30
    assert hc.hook_seconds("S" * 64 + "FFF" + "S" * 30) == 64 / 30  # a full-face frame ends the hook too
    assert hc.hook_seconds("S" * 200) == hc.MAX_HOOK_SRC
    assert hc.hook_seconds("GSSS") == 0.0


def test_every_layout_sits_right_under_the_safe_zone_and_keeps_the_grid() -> None:
    # v3 put the cards at y 303 (a dark strip of 35 px under the safe zone); v4 at 276
    assert [c.reel for c in hc.CARDS] == [1, 2, 3, 4, 5]
    for c in hc.CARDS:
        assert hc.layout_errors(c) == [], c.reel
        assert hc.card_top(c) == hc.CARD_TOP + hc.SHIFT == 276


def test_layout_check_catches_a_broken_grid_and_a_low_card() -> None:
    card = hc.Card(9, 0.0, pieces=(hc.Piece(0, 120, 1080, 658, 0, 120 + 162),))  # v3 shift, phase 135
    errors = hc.layout_errors(card)
    assert any("safe zone" in e for e in errors) and any("grid" in e for e in errors)


def test_every_hook_has_logo_headline_and_points_with_the_tool_first() -> None:
    # v4: reels 1, 2, 3, 5 kept the reel's two-column card (half-empty right card, no logo in 1 and 5)
    tools = {"Claude": hc.CLAUDE, "Codex": hc.CODEX}
    for c in hc.CARDS:
        if c.reel == 4:
            continue
        hook = c.hook
        assert hook is not None and not c.pieces, c.reel  # all drawn, nothing half empty from the frame
        assert len(hook.points) == 3, c.reel  # v6: three concrete points per hook
        first = hook.title.split()[0]
        assert first in ("Claude", "Codex", "AI-агенты"), hook.title
        want = (hc.CLAUDE, hc.CODEX) if first == "AI-агенты" or "и Codex" in hook.title else (tools[first],)
        assert hook.logos == want, c.reel
    assert "#D97757" in hc.CLAUDE.read_text(encoding="utf-8")  # the Claude orange, not a mono glyph


def test_reel_4_has_the_headline_and_the_filled_slots() -> None:
    r4 = next(c for c in hc.CARDS if c.reel == 4)
    assert r4.headline is not None and r4.headline.text == "Codex за выходные"
    assert r4.headline.logo == hc.CODEX and r4.headline.y == hc.card_top(r4)
    # v6: as in the owner's example, the Codex logo after «Скачать Codex» (row 1) and in the bar, not only the headline
    assert [lg.file for lg in r4.logos] == [hc.CODEX, hc.CODEX]
    row1_cy = 210 + hc.R4_ROWS[0][1]
    assert abs(r4.logos[0].y + r4.logos[0].size // 2 - row1_cy) <= 2 and r4.logos[0].x >= 549
    assert r4.logos[1].y >= 590 + hc.R4_TILE_DY and r4.logos[1].multiply and r4.overlay
    assert r4.base >= 3.5  # the final state: numbers in the slots, not the empty slots of 0 s
    assert r4.still != 0.5  # the eyes are half closed at 0.5 s


def test_hook_items_follow_the_example_and_leave_no_wide_gap() -> None:
    for n in (2, 3, 4):
        hook = hc.Hook("Codex", (hc.CODEX,), tuple(f"p{i}" for i in range(n)), "Codex", "за выходные")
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


def test_layer_items_paint_in_order() -> None:
    r4 = next(c for c in hc.CARDS if c.reel == 4)
    kinds = [it["kind"] for it in hc.layer_items(r4)]
    assert kinds[0] == "rect"  # the dark row panel under the rows
    assert kinds.count("logo") == 2 and kinds[-1] == "card"
    r1 = next(c for c in hc.CARDS if c.reel == 1)
    kinds = [it["kind"] for it in hc.layer_items(r1)]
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


def test_v6_hooks_carry_the_owner_texts_exactly() -> None:
    want = {
        1: ("Claude и Codex", ("Сделать агента под задачу", "Запустить проект за вечер", "Автоматизировать рутину"),
            "Лучшие агенты 2027"),
        2: ("Claude и Codex", ("Поставить Claude Code", "Подключить Codex", "Собрать первого агента"),
            "Освоить за выходные"),
        3: ("Claude за выходные", ("Поставить Claude Code", "Дать первую задачу", "Получить готовый результат"),
            "Первая задача за выходные"),
        5: ("AI-агенты в бизнесе", ("Найти рутину для агента", "Собрать агента для заявок", "Запустить в работу"),
            "Ваш бизнес в 2027"),
    }
    for c in hc.CARDS:
        if c.reel in want:
            h = c.hook
            assert h is not None
            assert (h.title, h.points, f"{h.bar} {h.chip}") == want[c.reel], c.reel


def test_final_puts_the_hook_on_the_sped_up_reel_and_never_speeds_it_again() -> None:
    # owner 02.12.2026: the cut is sped up before the graphics; the final adds the hook and loudness only
    graph = hc.final_video_graph(2.6)
    assert "enable='lt(t,2.600)'" in graph and "shortest=1" in graph  # hook only over its seconds, reel length kept
    assert "setpts" not in graph  # finished graphics are never sped up
    assert hc.hook_seconds("S" * 200, hc.MAX_HOOK_FINAL) == 3.0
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


def test_final_takes_the_hook_frames_on_the_sped_up_timeline() -> None:
    #: the final gets a reel built on the x1.4 cut, so reel 4's complete checklist (3.9 s of the pre-speed
    # render) is at 2.79 s, inside the 2.83 s opening split; with the old times the final refused reel 4.
    r4 = next(c for c in hc.CARDS if c.reel == 4)
    fast = hc.on_sped_timeline(r4)
    assert fast.base == round(3.9 / hc.SPEED, 3) < 2.83
    r5 = hc.on_sped_timeline(next(c for c in hc.CARDS if c.reel == 5))
    assert [p.t for p in r5.patches] == [0.0, round(1.5 / hc.SPEED, 3)]
    assert hc.layout_errors(fast) == []
