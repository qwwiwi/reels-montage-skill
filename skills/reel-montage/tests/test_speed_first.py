"""Speed-up before the graphics: ffmpeg chain and word re-timing; one real run on a generated clip."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

import reel_plan as rp
import speed_first as sf


def test_command_speeds_video_and_audio_once() -> None:
    cmd = sf.speed_command(Path("cut.mp4"), Path("out.mp4"))
    graph = cmd[cmd.index("-filter_complex") + 1]
    assert graph == "[0:v]setpts=PTS/1.4[v];[0:a]atempo=1.4,apad[a]" and "-shortest" in cmd
    with pytest.raises(ValueError):
        sf.speed_command(Path("a"), Path("b"), 3.0)


def test_words_are_divided_and_clamped() -> None:
    payload = {"recogniser": "x", "duration": 14.0, "words": [{"w": "Раз", "start": 0.7, "end": 1.4},
                                                              {"w": "конец", "start": 13.8, "end": 14.2}]}
    out = sf.scale_words(payload, 1.4, 10.0)
    assert out["duration"] == 10.0 and out["speed"] == 1.4
    assert out["words"] == [{"w": "Раз", "start": 0.5, "end": 1.0}, {"w": "конец", "start": 9.857, "end": 10.0}]
    assert payload["words"][0]["start"] == 0.7  # the input is not changed


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg missing")
def test_real_run_and_refuses_a_second_speed_up(tmp_path: Path) -> None:
    cut = tmp_path / "cut.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=320x240:r=30:d=2.8", "-f", "lavfi",
                    "-i", "sine=f=440:d=2.8", "-shortest", "-c:v", "libx264", "-c:a", "aac", str(cut)], check=True)
    words = tmp_path / "words.json"
    words.write_text(json.dumps({"duration": 2.8, "words": [{"w": "раз", "start": 1.4, "end": 2.1}]}), encoding="utf-8")
    out_cut, out_words = tmp_path / "cut-x1.4.mp4", tmp_path / "words-x1.4.json"
    argv = ["--cut", str(cut), "--words", str(words), "--out-cut", str(out_cut), "--out-words", str(out_words)]
    assert sf.main(argv) == 0
    assert abs(sf.probe_duration(out_cut) - 2.0) < 0.1
    streams = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=duration", "-of", "csv=p=0", str(out_cut)],
                             check=True, capture_output=True, text=True).stdout.split()
    video_s, audio_s = (float(x) for x in streams)
    assert abs(video_s - audio_s) <= 0.04  # the post-render check allows 40 ms between the reel's and the cut's audio
    loaded = rp.load_words(out_words)
    assert (loaded[0].start, loaded[0].end) == (1.0, 1.5)
    assert sf.main(["--cut", str(out_cut), "--words", str(out_words), "--out-cut", str(tmp_path / "x.mp4"),
                    "--out-words", str(tmp_path / "x.json")]) == 2


def test_plan_seconds_are_divided_words_and_other_numbers_stay() -> None:
    # reel 1 of the ads: «after: 41.0» of the unsped cut is past the end of the 32.5 s sped-up cut
    plan = {"shots": [{"from": 0, "type": "split"}, {"from": {"word": "Поэтому", "after": 41.0}, "type": "split"}],
            "scenes": [{"shot": 1, "kind": "hc_meter", "meters": [{"pct": 18, "from": 70, "at": {"word": "a", "plus": 0.7}}],
                        "intro": {"text": "x", "at": 0.7, "cps": 14}, "items": [{"text": "y", "show_at": 1.4}]}],
            "cta": {"from": {"word": "b", "after": 7.0, "before": 14.0}, "to": "end"}}
    out = sf.scale_plan(plan, 1.4)
    assert out["shots"][1]["from"] == {"word": "Поэтому", "after": 29.286} and out["shots"][0]["from"] == 0
    meter = out["scenes"][0]["meters"][0]
    assert meter == {"pct": 18, "from": 70, "at": {"word": "a", "plus": 0.5}}  # a percentage is not a time
    assert out["scenes"][0]["intro"] == {"text": "x", "at": 0.5, "cps": 14} and out["scenes"][0]["items"][0]["show_at"] == 1.0
    assert out["scenes"][0]["shot"] == 1 and out["cta"] == {"from": {"word": "b", "after": 5.0, "before": 10.0}, "to": "end"}
    assert plan["shots"][1]["from"]["after"] == 41.0  # the input is not changed
