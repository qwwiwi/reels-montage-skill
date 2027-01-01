"""The one-command example a newcomer runs before using their own footage."""

import json
import os
import subprocess
import sys
from pathlib import Path

DEMO = Path(__file__).resolve().parent.parent / "examples" / "demo.sh"


def test_demo_command_makes_a_vertical_mp4_from_a_generated_clip(tmp_path: Path) -> None:
    subprocess.run(["bash", str(DEMO), str(tmp_path)], check=True, env={**os.environ, "PYTHON": sys.executable},
                   capture_output=True, text=True)
    out = tmp_path / "demo-montage.mp4"
    probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-of", "json", "-show_streams", str(out)],
                                      check=True, capture_output=True, text=True).stdout)
    video = next(s for s in probe["streams"] if s["codec_type"] == "video")
    assert (video["width"], video["height"]) == (1080, 1920)
    assert any(s["codec_type"] == "audio" for s in probe["streams"])
