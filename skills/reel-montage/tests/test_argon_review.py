"""Argon review client: prompt per step, request body, answer parsing, key handling (no network)."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

import argon_review as ar


def test_every_step_has_its_checklist_and_the_answer_format() -> None:
    for step in ("source", "rough-cut", "storyboard", "final"):
        prompt = ar.build_prompt(step, words="Привет мир", plan='{"shots": []}', note="v2")
        assert ar.STEP_CHECKS[step] in prompt and ar.ANSWER_FORMAT in prompt
        assert "Привет мир" in prompt and '{"shots": []}' in prompt and "v2" in prompt
        assert "never covers the face" in prompt
    with pytest.raises(ar.ReviewError):
        ar.build_prompt("publish")


def test_payload_carries_frames_in_order_and_asks_for_no_retention() -> None:
    body = ar.build_payload("vendor/model", "check", [(0.0, b"\xff\xd8a"), (0.5, b"\xff\xd8b")], video=b"mp4")
    content = body["messages"][0]["content"]
    kinds = [c["type"] for c in content]
    assert kinds == ["text", "text", "image_url", "text", "image_url", "video_url"]
    assert content[1]["text"] == "frame t=0.00s" and content[3]["text"] == "frame t=0.50s"
    assert content[2]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert body["provider"] == {"data_collection": "deny", "zdr": True} and body["model"] == "vendor/model"
    with pytest.raises(ar.ReviewError, match="ARGON_MODEL"):
        ar.build_payload("", "check", [])


def test_parse_fenced_answer_sorts_findings_and_keeps_verdict() -> None:
    text = """Here it is:
```json
{"score": 6, "verdict": "fix", "findings": [
  {"t": "12.5", "problem": "caption over the chin", "fix": "move above the head", "severity": "HIGH"},
  {"t": 3, "problem": "card text 24 px", "fix": "enlarge to 40 px"},
  {"t": 1, "problem": "", "fix": "dropped: no problem"},
  "garbage"
]}
```"""
    review = ar.parse_review(text)
    assert review.verdict == "FIX" and review.score == 6
    assert [(f.t, f.severity) for f in review.findings] == [(3.0, "medium"), (12.5, "high")]
    out = ar.format_review(review)
    assert out.splitlines()[0] == "VERDICT: FIX  score 6/10" and "[ 12.50s] (high) caption over the chin -> move above the head" in out


def test_missing_verdict_follows_findings_and_non_json_fails() -> None:
    assert ar.parse_review('{"findings": []}').verdict == "PASS"
    assert ar.parse_review('{"findings": [{"t": 2, "problem": "jump cut"}]}').verdict == "FIX"
    with pytest.raises(ar.ReviewError):
        ar.parse_review("looks great to me")


def test_no_key_no_call_and_key_never_in_errors(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ar.ReviewError, match="OPENROUTER_API_KEY"):
        ar.call_openrouter({"model": "m"}, "", ar.DEFAULT_BASE_URL)

    secret = "test-secret-value-123"

    def fake_urlopen(req: object, timeout: float) -> object:
        raise ar.urllib.error.URLError("refused")

    monkeypatch.setattr(ar.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(ar.ReviewError) as exc:
        ar.call_openrouter({"model": "m"}, secret, "http://127.0.0.1:9")
    assert secret not in str(exc.value)


def test_cli_dry_run_needs_no_key(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("ARGON_MODEL", raising=False)
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"shots": [{"type": "split"}]}), encoding="utf-8")
    caplog.set_level("INFO")
    assert ar.main(["--step", "storyboard", "--plan", str(plan), "--dry-run"]) == 0
    assert "<ARGON_MODEL>" in caplog.text and "split" in caplog.text
    assert ar.main(["--step", "final", "--dry-run"]) == 2          # final needs --video


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_frames_are_taken_with_their_times(tmp_path: Path) -> None:
    clip = tmp_path / "c.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=108x192:rate=30:duration=3",
                    "-pix_fmt", "yuv420p", str(clip)], check=True)
    frames = ar.extract_frames(clip, fps=2, max_frames=3, width=54)
    assert len(frames) == 3 and frames[0][0] == 0.0
    assert all(jpg[:2] == b"\xff\xd8" for _, jpg in frames)
    assert [t for t, _ in frames] == sorted(t for t, _ in frames)
