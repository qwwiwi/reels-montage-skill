"""Hook drafts: per-frame crop of a finished reel and the draft texts (owner review 02.12.2026)."""

import re

import hook_drafts as hd


def test_runs_are_inclusive_frame_ranges() -> None:
    assert hd.runs("SSFFFSSF", "F") == [(2, 4), (7, 7)]
    assert hd.runs("SSSS", "F") == []


def test_crop_takes_split_bottom_half_and_full_face_below_captions() -> None:
    only_split = hd.crop_filter("SSSS")
    assert f":{hd.SPLIT_Y}," in only_split and "if(" not in only_split
    mixed = hd.crop_filter("SSFFS")
    assert f"'if(between(n,2,3),{hd.FULL_Y},{hd.SPLIT_Y})'" in mixed
    # the 9:16 window is scaled to the full frame, and stays inside the bottom half of a split frame
    assert "scale=1080:1920" in mixed
    assert hd.SPLIT_Y + hd.CROP_H <= 1920 and hd.CROP_X + hd.CROP_W <= 1080
    assert abs(hd.CROP_W / hd.CROP_H - 1080 / 1920) < 0.002


def test_draft_texts_start_with_the_tool_and_stay_short() -> None:
    assert [d.reel for d in hd.DRAFTS] == [1, 2, 3, 4, 5]
    for d in hd.DRAFTS:
        words = (d.tool + " " + " ".join(d.lines)).replace("[", "").replace("]", "").split()
        assert 2 <= len(words) <= 6, d
        assert re.match(r"(Claude|Codex|AI-агенты)", d.tool), d
        assert any("[" in line for line in d.lines), f"reel {d.reel}: one accent marker"
    first = hd.DRAFTS[0]
    assert (first.tool + " ".join(first.lines)).count("2027") == 1


def test_speed_and_lengths() -> None:
    assert hd.SPEED == 1.4
    assert abs(hd.SRC_SECONDS - 5.6) < 1e-9
