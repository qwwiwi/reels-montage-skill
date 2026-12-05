"""The approved ad-reel canon (02.12.2026) stays written down, and SKILL.md points to it."""

import re
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
ADS = SKILL / "references" / "ads-canon.md"
SKILL_MD = SKILL / "SKILL.md"
HEADING = "# Рекламные рилсы – утверждённый канон (02.12.2026)"


def test_ads_canon_section_lists_every_approved_rule() -> None:
    body = ADS.read_text(encoding="utf-8")
    assert body.startswith(HEADING)
    markers = [
        "Hook v6", "speed_first", "smooth.py", "over canon 2/3", "phrase", "≥ 1 s", "≥ 2.5 s", "1.2 s",
        "3 s", "split instead", "capitals", "inside a word", "No dates", "-14 LUFS", "safe zone", "find_logo.py",
        "Meta", "Ссылка ниже", "0.38 s",
    ]
    missing = [m for m in markers if m not in body]
    assert not missing, missing


def test_ads_canon_states_precedence_and_known_gaps() -> None:
    body = ADS.read_text(encoding="utf-8")
    assert "Which rule wins" in body
    assert "Known gaps, next pass" in body
    assert "1 s before" in body and "2.5–3 s" in body


def test_skill_points_to_the_ads_canon_and_its_config() -> None:
    text = SKILL_MD.read_text(encoding="utf-8")
    assert "references/ads-canon.md" in text and "examples/ads/rhythm-ads-smooth.json" in text
    assert (SKILL / "examples" / "ads" / "rhythm-ads-smooth.json").is_file()


def test_every_reference_named_in_the_docs_exists() -> None:
    docs = [SKILL_MD, *sorted((SKILL / "references").glob("*.md"))]
    for doc in docs:
        for name in re.findall(r"`(?:references/)?([a-z-]+\.md)`", doc.read_text(encoding="utf-8")):
            if name in {"NOTICE.md", "README.md", "SKILL.md", "AGENTS.md", "CLAUDE.md"}:
                continue
            assert (SKILL / "references" / name).is_file(), f"{doc.name} names missing {name}"
