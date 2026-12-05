# AGENTS.md

Instructions for Codex (and any agent that reads AGENTS.md) in this repository.

## What is here

One skill: `skills/reel-montage/` – montage of vertical talking-head reels (1080x1920): cut repeated takes, speed up x1.4,
build animation and captions in HyperFrames by a fixed canon, check the render on real frames, optional step reviews by a
video-capable model through OpenRouter («Argon»).

## How to work

1. When the user asks to make, edit or cut a reel («собери рилс», «смонтируй», «вырежи дубли», «рекламный рилс»), read
   `skills/reel-montage/SKILL.md` first and follow its «Workflow» step by step. Read the `references/` files it names before
   the step that needs them (`canon.md` always; `ads-canon.md` for an ad reel).
2. Run the scripts from `skills/reel-montage/` with its venv: `.venv/bin/python scripts/<name>.py …` (setup: README.md).
3. Never relax a gate to make a build pass: fix the plan. Look at the frames yourself before saying the reel is done.
4. Hard rules: a caption never covers the face; nothing of ours in y 1520–1920 or above y 115; text on screen is only what the
   author said.
5. Argon review: only when `OPENROUTER_API_KEY` and `ARGON_MODEL` are set in the environment
   (`scripts/argon_review.py --step …`). Never print the key, never write it into a file. Without a key, review each step
   yourself with the checklists in `scripts/argon_review.py`.
6. Use the strongest available model and reasoning level for montage steps (frame judgement); do not delegate them to small
   models.
7. Do not publish anything. Hand over the file and the report.

## Checks

`scripts/check.sh` from the repository root: pytest of the skill (offline) and a syntax check of the Node helpers.
