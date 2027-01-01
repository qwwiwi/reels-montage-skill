"""minimal-montage: font fallback, logo parameter, transcript formats and one real ffmpeg render."""

import json
import subprocess
import sys
import types
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import montage  # noqa: E402


def _file(tmp: Path, name: str) -> Path:
    path = tmp / name
    path.write_bytes(b"x")
    return path


def test_font_falls_back_to_the_next_system_when_the_first_is_missing(tmp_path: Path) -> None:
    bold, regular = _file(tmp_path, "linux-bold.ttf"), _file(tmp_path, "linux.ttf")
    candidates = ((tmp_path / "mac.ttc", 1, tmp_path / "mac.ttc", 10), (bold, 0, regular, 0))
    fonts = montage.find_fonts(None, None, candidates, fc_match=lambda _: None)
    assert (fonts.bold.path, fonts.medium.path) == (bold, regular)


def test_font_option_wins_and_fontconfig_is_the_last_resort(tmp_path: Path) -> None:
    mine, found = _file(tmp_path, "mine.ttf"), _file(tmp_path, "found.ttf")
    assert montage.find_fonts(mine, None, (), fc_match=lambda _: None).medium.path == mine
    assert montage.find_fonts(None, None, (), fc_match=lambda _: found).bold.path == found
    with pytest.raises(SystemExit, match="--font"):
        montage.find_fonts(None, None, (), fc_match=lambda _: None)


def test_logo_is_a_file_with_an_optional_label(tmp_path: Path) -> None:
    icon = _file(tmp_path, "icon.png")
    assert montage.parse_logo(f"{icon}=My tool") == (icon, "My tool")
    assert montage.parse_logo(str(icon)) == (icon, "")
    with pytest.raises(SystemExit, match="Logo not found"):
        montage.parse_logo(str(tmp_path / "nope.png"))


@pytest.mark.parametrize("key", ["word", "w"])
def test_transcript_of_groq_and_of_the_local_transcriber_are_both_read(tmp_path: Path, key: str) -> None:
    tr = tmp_path / "tr.json"
    tr.write_text(json.dumps({"words": [{key: " Привет", "start": 0.5, "end": 0.9}]}), encoding="utf-8")
    assert montage.load_words(tr) == [montage.Word("Привет", 0.5, 0.9)]


def test_local_engine_writes_the_words(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    word = types.SimpleNamespace(word=" раз", start=0.1, end=0.4)

    class Model:
        def __init__(self, name: str, device: str, compute_type: str) -> None:
            assert (name, device, compute_type) == ("tiny", "cpu", "int8")

        def transcribe(self, audio: object, language: str, word_timestamps: bool) -> tuple[list, None]:
            # samples, not a path: faster-whisper's own decoder breaks with some PyAV versions
            assert not isinstance(audio, str) and 15000 < len(audio) < 17000
            assert word_timestamps and language == "ru"
            return [types.SimpleNamespace(words=[word])], None

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=Model))
    src = tmp_path / "in.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=duration=1", str(src)], check=True)
    out = tmp_path / "tr.json"
    montage.transcribe_local(src, out, "tiny", "ru")
    assert montage.load_words(out) == [montage.Word("раз", 0.1, 0.4)]


def test_renders_a_vertical_mp4_with_title_logo_captions_and_sound(tmp_path: Path) -> None:
    src = tmp_path / "in.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=540x960:rate=30",
                    "-f", "lavfi", "-i", "sine=frequency=440", "-t", "3", "-pix_fmt", "yuv420p", "-shortest",
                    str(src)], check=True)
    words = tmp_path / "words.json"
    words.write_text(json.dumps({"words": [{"word": "первое", "start": 0.75, "end": 1.2},
                                           {"word": "слово.", "start": 1.3, "end": 1.8}]}), encoding="utf-8")
    logo = tmp_path / "logo.png"
    Image.new("RGBA", (64, 64), (0, 128, 255, 255)).save(logo)
    out = tmp_path / "out.mp4"
    work = tmp_path / "work"
    assert montage.main(["--input", str(src), "--out", str(out), "--transcript", str(words), "--title", "Заголовок",
                         "--logo", f"{logo}=Сервис", "--head-top-px", "600", "--workdir", str(work),
                         "--review-frames", "1"]) == 0
    probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-of", "json", "-show_streams", "-show_format",
                                       str(out)], check=True, capture_output=True, text=True).stdout)
    video = next(s for s in probe["streams"] if s["codec_type"] == "video")
    assert (video["width"], video["height"]) == (1080, 1920)
    assert any(s["codec_type"] == "audio" for s in probe["streams"])
    assert float(probe["format"]["duration"]) == pytest.approx(2.5, abs=0.15)  # trim = 0.75 - 0.25
    assert (work / "header.png").is_file() and (work / "cap000.png").is_file()


def _clip(path: Path, seconds: str = "2", *extra: str) -> Path:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:size=270x480:rate=30",
                    "-t", seconds, "-pix_fmt", "yuv420p", *extra, str(path)], check=True)
    return path


def test_a_transcript_of_another_video_is_not_reused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def fake(video: Path, out_json: Path, model: str, language: str) -> None:
        calls.append(video.name)
        montage.save_words(out_json, [{"word": video.stem, "start": 0.3, "end": 0.6}], video)

    monkeypatch.setattr(montage, "transcribe_local", fake)
    first, second = _clip(tmp_path / "a.mp4"), _clip(tmp_path / "b.mp4", "1.5")
    for src in (first, first, second):  # the same --out, as in the README command
        montage.main(["--input", str(src), "--out", str(tmp_path / "story.mp4"), "--review-frames", "0"])
    assert calls == ["a.mp4", "b.mp4"]


def test_only_one_caption_is_on_the_frame_where_the_next_one_starts(tmp_path: Path) -> None:
    left, right = Image.new("RGBA", (1080, 100)), Image.new("RGBA", (1080, 100))
    left.paste((255, 0, 0, 255), (0, 0, 500, 100))
    right.paste((0, 0, 255, 255), (580, 0, 1080, 100))
    left.save(tmp_path / "l.png")
    right.save(tmp_path / "r.png")
    out = tmp_path / "out.mp4"
    montage.render(_clip(tmp_path / "in.mp4"), out, 0.0, [montage.Overlay(tmp_path / "l.png", 100, 0.0, 1.0),
                                                          montage.Overlay(tmp_path / "r.png", 100, 1.0, 2.0)], 21)
    frame = tmp_path / "f.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(out), "-vf", r"select=eq(n\,30)", "-frames:v", "1",
                    str(frame)], check=True)
    im = Image.open(frame).convert("RGB")
    assert im.getpixel((900, 150))[2] > 200 and im.getpixel((200, 150))[0] < 60


def test_a_broken_video_shows_what_ffmpeg_said(tmp_path: Path) -> None:
    broken = _file(tmp_path, "broken.mov")
    with pytest.raises(SystemExit, match="broken.mov"):
        montage.main(["--input", str(broken), "--out", str(tmp_path / "o.mp4"), "--captions", "off", "--trim", "0"])


def test_an_hdr_recording_is_warned_about(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    hdr = _clip(tmp_path / "hdr.mp4", "1", "-vf",
                "setparams=color_primaries=bt2020:color_trc=arib-std-b67:colorspace=bt2020nc")
    montage.main(["--input", str(hdr), "--out", str(tmp_path / "o.mp4"), "--captions", "off", "--trim", "0",
                  "--review-frames", "0"])
    assert "HDR" in caplog.text


def test_a_fix_of_two_words_is_refused_instead_of_doing_nothing() -> None:
    with pytest.raises(SystemExit, match="one word"):
        montage.parse_fixes(["клод код=Claude Code"], None)


def test_a_title_that_does_not_fit_above_the_head_stops_the_render(tmp_path: Path) -> None:
    src = _clip(tmp_path / "in.mp4")
    out = tmp_path / "out.mp4"
    with pytest.raises(SystemExit) as stop:
        montage.main(["--input", str(src), "--out", str(out), "--captions", "off", "--trim", "0", "--title",
                      "Заголовок", "--head-top-px", "200", "--workdir", str(tmp_path / "work")])
    header_h = Image.open(tmp_path / "work" / "header.png").height
    missing = montage.HEADER_MIN_Y - (200 - montage.HEADER_GAP - header_h)
    assert f"на {missing} пикс" in str(stop.value)
    assert not out.exists()


def test_font_medium_alone_is_used_and_checked(tmp_path: Path) -> None:
    bold, regular, mine = _file(tmp_path, "b.ttf"), _file(tmp_path, "r.ttf"), _file(tmp_path, "mine.ttf")
    candidates = ((bold, 0, regular, 0),)
    fonts = montage.find_fonts(None, mine, candidates, fc_match=lambda _: None)
    assert (fonts.bold.path, fonts.medium.path) == (bold, mine)
    with pytest.raises(SystemExit, match="nope.ttf"):
        montage.find_fonts(None, tmp_path / "nope.ttf", candidates, fc_match=lambda _: None)
