"""stories scripts: editor-like plates on a frame and subtitles around a video circle."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageChops, ImageFont

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / "scripts"))

import circle_subtitles  # noqa: E402
import plates  # noqa: E402


def _json(path: Path, data: object) -> Path:
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def test_plates_go_over_a_photo_and_over_a_plain_slide(tmp_path: Path) -> None:
    Image.new("RGB", (1600, 1200), (200, 0, 0)).save(tmp_path / "photo.jpg")
    spec = _json(tmp_path / "frames.json", {"frames": [
        {"name": "1", "photo": "photo.jpg", "plates": [{"lines": ["белая плашка"], "y": 400}]},
        {"name": "2", "color": "#18181B", "plates": [{"lines": ["тёмная", "плашка"], "y": 900, "style": "dark"}]},
    ]})
    assert plates.main(["--spec", str(spec), "--out", str(tmp_path / "out")]) == 0
    first = Image.open(tmp_path / "out" / "1.jpg").convert("RGB")
    assert first.size == (1080, 1920)
    assert min(first.getpixel((540, 404))) > 235  # the white plate
    assert first.getpixel((540, 1000))[0] > 180 and first.getpixel((540, 1000))[1] < 40  # the photo
    second = Image.open(tmp_path / "out" / "2.jpg").convert("RGB")
    assert second.size == (1080, 1920) and max(second.getpixel((20, 20))) < 40


def test_a_line_that_does_not_fit_is_named(tmp_path: Path) -> None:
    spec = _json(tmp_path / "frames.json", {"frames": [
        {"name": "1", "color": "#000000", "plates": [{"lines": ["очень длинная строка " * 5], "y": 400}]},
    ]})
    with pytest.raises(SystemExit, match="too wide"):
        plates.main(["--spec", str(spec), "--out", str(tmp_path / "out")])


def test_circle_video_gets_a_title_and_subtitles(tmp_path: Path) -> None:
    video = tmp_path / "circle.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:size=400x400:rate=30",
                    "-f", "lavfi", "-i", "sine=frequency=440", "-t", "3", "-pix_fmt", "yuv420p", str(video)],
                   check=True)
    captions = _json(tmp_path / "captions.json", {"title": ["заголовок"], "captions": [
        {"start": 0.5, "text": "первая строка|вторая строка"}, {"start": 1.8, "text": "дальше"},
    ]})
    out = tmp_path / "out.mp4"
    assert circle_subtitles.main(["--video", str(video), "--captions", str(captions), "--out", str(out)]) == 0
    probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-of", "json", "-show_streams", "-show_format",
                                       str(out)], check=True, capture_output=True, text=True).stdout)
    stream = next(s for s in probe["streams"] if s["codec_type"] == "video")
    assert (stream["width"], stream["height"]) == (1080, 1920)
    assert any(s["codec_type"] == "audio" for s in probe["streams"])
    assert float(probe["format"]["duration"]) == pytest.approx(3.0, abs=0.15)
    frame = tmp_path / "f.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "1", "-i", str(out), "-frames:v", "1", str(frame)],
                   check=True)
    im = Image.open(frame).convert("RGB")
    assert im.getpixel((540, 962))[0] > 200  # the centre of the circle shows the video
    assert max(im.getpixel((120, 540))) < 60  # its square corner is cut to the dark slide


@pytest.mark.parametrize("starts", [[1.0, 0.5], [0.0, 9.0]])
def test_caption_times_must_rise_and_stay_inside_the_video(starts: list[float]) -> None:
    items = [{"start": s, "text": "x"} for s in starts]
    with pytest.raises(SystemExit, match="start"):
        circle_subtitles.caption_spans(items, 3.0)


def test_the_shipped_examples_run(tmp_path: Path) -> None:
    assert plates.main(["--spec", str(SKILL / "examples" / "frames.json"), "--out", str(tmp_path)]) == 0
    assert len(list(tmp_path.glob("*.jpg"))) == 3
    data = json.loads((SKILL / "examples" / "captions.json").read_text(encoding="utf-8"))
    assert circle_subtitles.caption_spans(data["captions"], 60.0)
    face = ImageFont.truetype(str(plates.find_font(None)), circle_subtitles.CAPTION_SIZE)
    base = Image.new("RGB", (1080, 1920), circle_subtitles.SLIDE)
    for caption in data["captions"]:  # every line fits the width and the space under the circle
        circle_subtitles.caption_frame(base, caption["text"], face)


def test_lines_must_be_a_list_not_one_string(tmp_path: Path) -> None:
    spec = _json(tmp_path / "frames.json", {"frames": [
        {"name": "1", "color": "#000000", "plates": [{"lines": "привет всем", "y": 400}]},
    ]})
    with pytest.raises(SystemExit, match="list"):
        plates.main(["--spec", str(spec), "--out", str(tmp_path / "out")])


def test_a_title_that_would_go_under_the_circle_is_refused(tmp_path: Path) -> None:
    video = _file_video(tmp_path)
    captions = _json(tmp_path / "c.json", {"title": ["раз", "два", "три"], "captions": [{"start": 0, "text": "x"}]})
    with pytest.raises(SystemExit, match="title"):
        circle_subtitles.main(["--video", str(video), "--captions", str(captions), "--out", str(tmp_path / "o.mp4")])


def _file_video(tmp: Path) -> Path:
    path = tmp / "circle.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=size=200x200:rate=30", "-t", "1",
                    "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


@pytest.mark.parametrize("name", ["../escape", "sub/inner", "..", "", "a\\b", ".hidden", True, None])
def test_a_frame_name_must_be_a_plain_file_name(tmp_path: Path, name: object) -> None:
    spec = _json(tmp_path / "frames.json", {"frames": [{"name": name, "color": "#000000"}]})
    (tmp_path / "out" / "sub").mkdir(parents=True)
    with pytest.raises(SystemExit, match="name"):
        plates.main(["--spec", str(spec), "--out", str(tmp_path / "out")])
    assert not list(tmp_path.rglob("*.jpg"))


def test_a_frame_never_overwrites_a_source_photo(tmp_path: Path) -> None:
    Image.new("RGB", (90, 160), (200, 0, 0)).save(tmp_path / "me.jpg")
    before = (tmp_path / "me.jpg").read_bytes()
    spec = _json(tmp_path / "frames.json", {"frames": [
        {"name": "first", "color": "#000000"},
        {"name": "ME", "color": "#000000"},  # the same file as me.jpg on macOS
        {"name": "3", "photo": "me.jpg"},
    ]})
    with pytest.raises(SystemExit, match="исходн"):
        plates.main(["--spec", str(spec), "--out", str(tmp_path)])
    assert (tmp_path / "me.jpg").read_bytes() == before
    assert not (tmp_path / "first.jpg").exists()  # refused before anything was written


def test_two_frames_never_share_a_file(tmp_path: Path) -> None:
    spec = _json(tmp_path / "frames.json", {"frames": [
        {"name": "cover", "color": "#000000"}, {"name": "Cover", "color": "#ffffff"},
    ]})
    with pytest.raises(SystemExit, match="одинаков"):
        plates.main(["--spec", str(spec), "--out", str(tmp_path / "out")])


def test_a_link_in_the_output_folder_is_not_followed(tmp_path: Path) -> None:
    outside = tmp_path / "outside.jpg"
    outside.write_bytes(b"keep")
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "1.jpg").symlink_to(outside)
    spec = _json(tmp_path / "frames.json", {"frames": [{"name": 1, "color": "#000000"}]})
    with pytest.raises(SystemExit, match="ссылк"):
        plates.main(["--spec", str(spec), "--out", str(tmp_path / "out")])
    assert outside.read_bytes() == b"keep"


def test_two_subtitle_lines_stay_between_the_circle_and_the_interface_zone() -> None:
    base = Image.new("RGB", (1080, 1920), circle_subtitles.SLIDE)
    face = ImageFont.truetype(str(plates.find_font(None)), circle_subtitles.CAPTION_SIZE)
    frame = circle_subtitles.caption_frame(base, "Щедрый ёж,|дуб и Йод", face)
    _, top, _, bottom = ImageChops.difference(frame, base).getbbox()
    assert top >= circle_subtitles.CIRCLE_Y + circle_subtitles.CIRCLE
    assert bottom <= 1520  # Instagram covers everything below


def test_a_third_subtitle_line_is_refused() -> None:
    base = Image.new("RGB", (1080, 1920), circle_subtitles.SLIDE)
    face = ImageFont.truetype(str(plates.find_font(None)), circle_subtitles.CAPTION_SIZE)
    with pytest.raises(SystemExit, match="двух строк"):
        circle_subtitles.caption_frame(base, "раз|два|три", face)
