"""Frame kinds of a rendered reel: what tells the hook where the opening split ends."""

import subprocess
from pathlib import Path

import split_frames


def test_split_full_face_and_graphics_only_frames_are_told_apart(tmp_path: Path) -> None:
    clip = tmp_path / "reel.mp4"
    half = "drawbox=w=iw:h=960:t=fill:color=gray"
    # 0-1 s split (dark top), 1-2 s full face (bright everywhere), 2-3 s graphics only (dark everywhere)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    f"color=c=black:s=1080x1920:r=30:d=3,{half}:y=960:enable='lt(t,2)',"
                    f"{half}:y=0:enable='between(t,0.999,1.999)'",
                    "-pix_fmt", "yuv420p", "-preset", "ultrafast", str(clip)], check=True)
    kinds = split_frames.frame_kinds(clip, 0.0)
    assert kinds == "S" * 30 + "F" * 30 + "G" * 30
