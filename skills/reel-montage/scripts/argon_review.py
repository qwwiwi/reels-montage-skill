"""Second-opinion review of a montage step by a video-capable model through OpenRouter («Argon review»).

Montage is Opus + Argon: after every step a video-capable reviewer looks at the real frames (and, optionally, the
video file itself) and lists what is wrong with a timecode and a concrete fix. The montage model then checks every
finding on the frames before fixing it: the reviewer mishears quiet sounds and invents text under blurs.

Steps (``--step``) and what the reviewer checks:

    source      raw take + words        false starts, repeated takes, unusable parts, ad-policy phrases (income, guarantees)
    rough-cut   cut.mp4 + keep map      complete thoughts, clean joins, no repeats, meaning intact
    storyboard  words + plan            hook and payoff, one visual per phrase, rhythm, closing action
    final       final.mp4 (+ refs)      the canon, captions, readability, sound; score + PASS/FIX

Environment (nothing else is read, nothing is written but stdout and ``--out``):

    OPENROUTER_API_KEY   required for a real call; never printed
    ARGON_MODEL          OpenRouter model id of the video-capable reviewer (required; see README)
    OPENROUTER_BASE_URL  optional, default https://openrouter.ai/api/v1

Usage:
    python3 argon_review.py --step final --video out/reel.mp4 [--words words.json] [--plan plan.json]
                            [--fps 2] [--max-frames 48] [--inline-video] [--out review.json] [--dry-run]

``--dry-run`` prints the request without the images and without calling the network (no key needed).
Exit codes: 0 = verdict PASS, 1 = verdict FIX (findings to work on), 2 = usage or API error.
"""

from __future__ import annotations

import argparse
import base64
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

LOG = logging.getLogger("argon_review")

DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
KEY_ENV = "OPENROUTER_API_KEY"
MODEL_ENV = "ARGON_MODEL"
BASE_ENV = "OPENROUTER_BASE_URL"

COMMON_RULES = (
    "You review one step of a vertical talking-head reel (1080x1920, speech usually in Russian). "
    "Look at the frames in order; each frame is labelled with its time in seconds. "
    "Report only real, visible or audible problems. Every finding needs a timecode (seconds), what is wrong, "
    "and one concrete change the editor should make. Do not invent text you cannot read: if a frame is blurred, say so. "
    "Hard rules of the method: a caption never covers the face; nothing of ours in y 1520-1920 (Instagram interface) "
    "or above y 115; on-screen text is only what the author said; frame 0 is sharp and readable."
)

STEP_CHECKS: dict[str, str] = {
    "source": (
        "Step 1 – the raw take. Find false starts, repeated takes of the same thought (keep the last complete one unless an "
        "earlier one is clearly cleaner), unusable parts (coughs, long silences, mistakes), and phrases an ad platform may "
        "reject: promises of income or money, guaranteed results, negative statements about the viewer, dates of events."
    ),
    "rough-cut": (
        "Step 2 – the rough cut. Check that every thought is complete, the joins are clean (no cut inside a word, no jump "
        "of pose that reads as a glitch, no doubled word at a join), no repeated take is left and the meaning is intact."
    ),
    "storyboard": (
        "Step 3 – the storyboard / plan. Check that the hook in the first 1.5-3 s states the promise and the reel pays it "
        "off, there is one visual per meaningful phrase, the rhythm alternates split / full-screen visual / speaker, and "
        "the reel ends with a clear call to action held on screen at least 2.5 s before the end."
    ),
    "final": (
        "Step 4 – the final render. Check the canon: exact 50/50 split (visual y 0-960, speaker y 960-1920), text at least "
        "32 px and readable at arm's length, contrast, no empty bands or decorative filler, smooth motion (one move at a "
        "time, no jerky springs or shakes), captions synced with the speech and never over the face, hook whole and sharp "
        "on frame 0, the ending's call to action fully shown at least 2.5 s before the last frame, sound level even. "
        "Give a score from 1 to 10 and a verdict PASS or FIX."
    ),
}

ANSWER_FORMAT = (
    "Answer with one JSON object only, no prose around it: "
    '{"score": <1-10 or null>, "verdict": "PASS" | "FIX", '
    '"findings": [{"t": <seconds>, "problem": "<what is wrong>", "fix": "<what to change>", '
    '"severity": "high" | "medium" | "low"}]}'
)


@dataclass
class Finding:
    """One problem the reviewer saw, with the time it is visible at and the change it asks for."""

    t: float | None
    problem: str
    fix: str
    severity: str = "medium"


@dataclass
class Review:
    """Parsed answer of the reviewer."""

    verdict: str
    score: float | None = None
    findings: list[Finding] = field(default_factory=list)
    raw: str = ""


class ReviewError(RuntimeError):
    """Usage, configuration or API error; the message never contains the key."""


def build_prompt(step: str, words: str | None = None, plan: str | None = None, note: str | None = None) -> str:
    """Return the text part of the request for ``step``.

    Args:
        step: one of ``STEP_CHECKS``.
        words: optional transcript text (plain text or JSON) of the clip.
        plan: optional plan JSON of the reel.
        note: optional free text from the editor (what changed since the last review).

    Returns:
        The prompt: common rules, the step checklist, the context and the answer format.
    """
    if step not in STEP_CHECKS:
        raise ReviewError(f"unknown step {step!r}; one of {', '.join(STEP_CHECKS)}")
    parts = [COMMON_RULES, STEP_CHECKS[step]]
    if words:
        parts.append(f"Transcript with word times:\n{words}")
    if plan:
        parts.append(f"Plan of the reel:\n{plan}")
    if note:
        parts.append(f"Editor's note:\n{note}")
    parts.append(ANSWER_FORMAT)
    return "\n\n".join(parts)


def build_payload(model: str, prompt: str, frames: list[tuple[float, bytes]], video: bytes | None = None) -> dict[str, Any]:
    """Build the OpenRouter chat-completions request.

    Args:
        model: OpenRouter model id.
        prompt: text from ``build_prompt``.
        frames: (time in seconds, JPEG bytes) in time order.
        video: optional MP4 bytes sent inline (only for models that accept video input).

    Returns:
        The JSON body. Provider routing asks for providers that do not keep or train on the data.
    """
    if not model:
        raise ReviewError(f"set {MODEL_ENV} to the OpenRouter id of a video-capable model")
    content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
    for t, jpg in frames:
        content.append({"type": "text", "text": f"frame t={t:.2f}s"})
        content.append({"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(jpg).decode()}})
    if video is not None:
        content.append({"type": "video_url", "video_url": {"url": "data:video/mp4;base64," + base64.b64encode(video).decode()}})
    return {
        "model": model,
        "messages": [{"role": "user", "content": content}],
        "temperature": 0.2,
        "provider": {"data_collection": "deny", "zdr": True},
    }


def _first_json_object(text: str) -> dict[str, Any]:
    """Return the first JSON object in ``text`` (models sometimes wrap it in a code fence)."""
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    candidates = [fenced.group(1)] if fenced else []
    start = text.find("{")
    if start != -1:
        candidates.append(text[start : text.rfind("}") + 1])
    for c in candidates:
        try:
            obj = json.loads(c)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            return obj
    raise ReviewError("the reviewer did not answer with a JSON object")


def _as_float(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        m = re.search(r"\d+(?:\.\d+)?", value)
        return float(m.group()) if m else None
    return None


def parse_review(text: str) -> Review:
    """Parse the reviewer's answer into a ``Review``.

    A missing verdict becomes FIX when there are findings and PASS otherwise; findings without a problem are dropped.
    """
    obj = _first_json_object(text)
    findings: list[Finding] = []
    raw_findings = obj.get("findings")
    for item in raw_findings if isinstance(raw_findings, list) else []:
        if not isinstance(item, dict):
            continue
        problem = str(item.get("problem") or "").strip()
        if not problem:
            continue
        severity = str(item.get("severity") or "medium").lower()
        findings.append(Finding(_as_float(item.get("t")), problem, str(item.get("fix") or "").strip(),
                                severity if severity in {"high", "medium", "low"} else "medium"))
    findings.sort(key=lambda f: (f.t is None, f.t or 0.0))
    verdict = str(obj.get("verdict") or "").upper()
    if verdict not in {"PASS", "FIX"}:
        verdict = "FIX" if findings else "PASS"
    return Review(verdict, _as_float(obj.get("score")), findings, text)


def format_review(review: Review) -> str:
    """Human-readable task list for the montage model: one line per finding, in time order."""
    head = f"VERDICT: {review.verdict}" + (f"  score {review.score:g}/10" if review.score is not None else "")
    lines = [head]
    for f in review.findings:
        t = f"{f.t:6.2f}s" if f.t is not None else "   ?   "
        lines.append(f"- [{t}] ({f.severity}) {f.problem}" + (f" -> {f.fix}" if f.fix else ""))
    if not review.findings:
        lines.append("- no findings")
    lines.append("Check every finding on the frames before fixing it; answer each one: fixed / not fixed + why.")
    return "\n".join(lines)


def extract_frames(video: Path, fps: float, max_frames: int, width: int = 540) -> list[tuple[float, bytes]]:
    """Grab JPEG frames from ``video`` with ffmpeg: ``fps`` per second, evenly thinned to ``max_frames``."""
    if not video.is_file():
        raise ReviewError(f"video not found: {video}")
    with tempfile.TemporaryDirectory() as tmp:
        pattern = Path(tmp) / "f_%05d.jpg"
        cmd = ["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"fps={fps},scale={width}:-2", "-q:v", "4", str(pattern)]
        try:
            subprocess.run(cmd, check=True, capture_output=True)
        except (OSError, subprocess.CalledProcessError) as exc:
            raise ReviewError(f"ffmpeg could not read frames from {video}: {exc}") from exc
        files = sorted(Path(tmp).glob("f_*.jpg"))
        if len(files) > max_frames:
            step = len(files) / max_frames
            files = [files[int(i * step)] for i in range(max_frames)]
        # frame n (1-based) of fps=F is the picture at (n - 1) / F seconds
        return [((int(f.stem.split("_")[1]) - 1) / fps, f.read_bytes()) for f in files]


def call_openrouter(payload: dict[str, Any], key: str, base_url: str, timeout: float = 300.0) -> str:
    """POST the request and return the text of the first choice."""
    if not key:
        raise ReviewError(f"set {KEY_ENV} in the environment (your own OpenRouter key)")
    req = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json", "X-Title": "reel-montage review"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:500]
        raise ReviewError(f"OpenRouter answered HTTP {exc.code}: {detail.replace(key, '***')}") from None
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise ReviewError(f"OpenRouter request failed: {type(exc).__name__}") from None
    try:
        return str(body["choices"][0]["message"]["content"])
    except (KeyError, IndexError, TypeError):
        raise ReviewError("OpenRouter answer has no choices[0].message.content") from None


def _read_optional(path: Path | None) -> str | None:
    if path is None:
        return None
    if not path.is_file():
        raise ReviewError(f"file not found: {path}")
    return path.read_text(encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    """CLI entry point; see the module docstring."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--step", required=True, choices=sorted(STEP_CHECKS))
    ap.add_argument("--video", type=Path, help="clip to review (frames are taken from it)")
    ap.add_argument("--words", type=Path, help="transcript (words.json or plain text)")
    ap.add_argument("--plan", type=Path, help="plan.json of the reel")
    ap.add_argument("--note", help="what changed since the last review")
    ap.add_argument("--fps", type=float, default=2.0)
    ap.add_argument("--max-frames", type=int, default=48)
    ap.add_argument("--inline-video", action="store_true", help="also send the MP4 itself (model must accept video input)")
    ap.add_argument("--out", type=Path, help="write the parsed review as JSON here")
    ap.add_argument("--dry-run", action="store_true", help="print the request without images and without calling the API")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        if args.step in {"source", "rough-cut", "final"} and args.video is None:
            raise ReviewError(f"--step {args.step} needs --video")
        prompt = build_prompt(args.step, _read_optional(args.words), _read_optional(args.plan), args.note)
        model = os.environ.get(MODEL_ENV, "")
        if args.dry_run:
            payload = build_payload(model or f"<{MODEL_ENV}>", prompt, [])
            LOG.info(json.dumps(payload, ensure_ascii=False, indent=1))
            return 0
        frames = extract_frames(args.video, args.fps, args.max_frames) if args.video else []
        video = args.video.read_bytes() if (args.inline_video and args.video) else None
        payload = build_payload(model, prompt, frames, video)
        text = call_openrouter(payload, os.environ.get(KEY_ENV, ""), os.environ.get(BASE_ENV, DEFAULT_BASE_URL))
        review = parse_review(text)
    except ReviewError as exc:
        LOG.error("argon_review: %s", exc)
        return 2
    sys.stdout.write(format_review(review) + "\n")
    if args.out:
        data = asdict(review)
        data.pop("raw")
        args.out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0 if review.verdict == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
