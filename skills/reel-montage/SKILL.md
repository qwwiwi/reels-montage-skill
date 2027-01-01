---
name: reel-montage
description: >-
  Animated montage of vertical talking-head reels (1080x1920, Russian speech by default): cut repeated takes out of a one-camera
  recording, speed it up x1.4, then build animation AND our own captions over it in HyperFrames (HTML + paused GSAP) by a fixed
  canon – exact 50/50 split, full-screen visuals and speaker «breaths», UI mock-ups from the speech, captions never over the
  face, a static written hook on frame 0, a call to action held at the end; ad reels have their own canon (smooth
  motion, phrase captions, -14 LUFS). Gates before and after the render fail on every rule; a video-capable reviewer (Argon via
  OpenRouter, optional) reviews every step. For a plain title and captions over one take use minimal-montage instead. Use for «make an animated reel», «cut the repeated takes»,
  «captions not on the face», «ad reel», and in Russian: «собери рилс», «анимированный рилс», «вырежи повторные
  дубли», «субтитры не на лице», «рекламный рилс», «анимация и монтаж по эталонам».
---

# reel-montage

Turns one raw vertical take of a person talking into a finished reel: **1. cut** (one take per thought) → **2. x1.4** →
**3. animation and captions** (HyperFrames) → **4. checks on the real frames** → hand over. Publishing is not part of the skill.

Captions and animation go through HyperFrames only: no second caption renderer (ffmpeg drawtext, ASS, moviepy). Every scene is
hand-built in Python (`scripts/scenes.py`, `scripts/scene_base.py`); the HyperFrames catalogue is not used.

Paths below are relative to this skill's folder (`skills/reel-montage/`). `RM` = `.venv/bin/python scripts` (a short form
in this text, not a shell variable: type it out in full).

## Model routing

Use the **strongest model you have for every montage step**: cut planning, storyboard, visuals, build, frame acceptance, review.
Montage is decided by judging frames and layout, and smaller models miss what is wrong on a frame. Our default is **Claude Opus at
medium effort** (in Codex: the strongest GPT model at high reasoning). Do not hand a montage step to a small/fast model, including
subagents and background jobs.

## Argon review at every step

Montage is **the montage model + Argon together**: a video-capable reviewer (Gemini 4 Argon through OpenRouter, zero-data-retention
routing) looks at the actual frames and is good at finding what is wrong; the montage model alone spends long searching for
problems. After every step Argon reviews the result and writes a short task (timecode, what is wrong, what to change); the montage
model checks each finding on the frames and fixes exactly that.

| Step | What Argon gets | What it checks |
|---|---|---|
| 1. Source | raw take + words | false starts, repeated takes, unusable parts, ad-policy phrases (income, guarantees) |
| 2. Rough cut | `cut.mp4` + keep map | complete thoughts, clean joins, no repeats, meaning intact |
| 3. Storyboard / plan | words + plan | hook and payoff, one visual per phrase, rhythm, closing action |
| 4. Final render | `final.mp4` | the canon, captions, readability, sound; score + PASS/FIX |

```bash
export OPENROUTER_API_KEY=...        # your own key, from your secret store; never in a file of this repo
export ARGON_MODEL=google/gemini-4-argon   # OpenRouter id of a video-capable model
.venv/bin/python scripts/argon_review.py --step source     --video source.mp4 --words words.source.raw.json
.venv/bin/python scripts/argon_review.py --step rough-cut  --video cut.mp4    --words words.json
.venv/bin/python scripts/argon_review.py --step storyboard --words words.json --plan plan.json
.venv/bin/python scripts/argon_review.py --step final      --video out/reel.mp4 --plan plan.json --out review.json
```

The script samples frames (2 per second, at most 48; `--inline-video` also sends the MP4 for models that take video), sends them
with the step's checklist and prints `VERDICT: PASS|FIX`, then one line per finding `[t] (severity) problem -> fix`. Exit 0 = PASS,
1 = FIX, 2 = error. `--dry-run` shows the request without calling the API.

Rules: every finding carries a timecode and a concrete fix; answer each one (fixed / not fixed + why); at most 2 fix loops per
step. Argon mishears quiet sounds and invents text under blurs – **verify every finding on the frames before fixing**. Without a
key the skill still works: do the same four reviews yourself with a fresh-context reviewer and the checklists in
`scripts/argon_review.py` (`STEP_CHECKS`).

## Canon and references

- `references/canon.md` – the 13 general rules (split 50/50, rhythm, states every 1.5 s, UI mock-ups from the speech, palette,
  captions, hook, ending, framing, smoothness, no filler, readable on a phone, spelling) and which script enforces each one.
- `references/ads-canon.md` – **ad reels**: hook card, x1.4 first, ad-safe text, no dates, «БЕСПЛАТНО» ending,
  -14 LUFS, smoothness over canon 2/3, phrase captions, panels ≥ 2.5 s, no full-screen graphics < 3 s, list rows; which rule wins.
- `references/style-and-delivery.md` – x1.4 before the graphics, the static hook card, no dates, choosing the hook, safe zones,
  duration freeze, loudness, verification before «done».
- `references/smooth-recipe.md` – motion timings and what is never used.
- `references/dynamics-moves.md` – optional moves (off by default): follow card, punch word, plus/minus pills, logo tiles, zoom.
- `references/logos-and-ui-kit.md` – brand logos (sources, licences, trademarks, `find_logo.py`) and the optional `hc_*` scenes
  from your own component library.
- `references/rules-and-limits.md` – rules worth repeating and known limits.

**Hard rules that beat everything:** a caption never covers the face; nothing of ours in y 1520–1920 or above y 115; text on screen
is only what the author said (numbers, names, terms) – no invented claims, handles or statistics.

## Prerequisites

`ffmpeg`/`ffprobe`, Python 3.12 venv with `requirements.txt`, Node 20+ with `npm install` in this folder (fonts and GSAP locally,
the render runs offline), the `hyperframes` CLI (0.9.x) with `hyperframes doctor` passing (it needs Chrome; set `CHROME_PATH` if it
is not in the default place). Put `HF_HOME` inside the project when recognising (the speech model downloads once). Set
`DO_NOT_TRACK=1` for the HyperFrames CLI. Argon review needs `OPENROUTER_API_KEY` and `ARGON_MODEL` (optional).

## Workflow

1. **Transcribe the raw take** (`RM/transcribe.py source.mp4 -o words.source.raw.json`); read the text per speech island
   (silences) and decide takes. Argon step 1.
2. **One take per thought.** Default: the last complete take; an earlier one stays only when clearly cleaner. False starts, slips
   and restarts go (a sentence said again with one word changed, the same linking word twice in a row, a call to action said three times).
   Write `keep.json` (source ranges, see `examples/keep-test-reel.json`), run `RM/cut_takes.py source.mp4 --keep keep.json -o cut.mp4`.
   Boundaries snap to the quietest 10 ms; pauses longer than 0.3 s shrink to 0.22 s. Re-transcribe the cut and read it: a cut
   inside a word shows as a stray fragment. Argon step 2.
3. **Words.** `RM/transcribe.py cut.mp4 -o words.raw.json`, `RM/proofread.py init/apply` (single-word fixes only).
   `RM/takes.py words.json` must print `{"repeats": 0}`; a deliberate repeat is listed in the plan's `repeats_ok`. The build gate runs
   the same check. **Then speed up x1.4 BEFORE anything is drawn**: `RM/speed_first.py --cut cut.mp4 --words words.json
   --out-cut cut-x1.4.mp4 --out-words words-x1.4.json [--plan plan.json --out-plan plan-x1.4.json]` (`setpts`+`atempo`, audio
   padded to the video length, words divided by 1.4; a plan written on the unsped cut gets its seconds divided too). From here on
   `cut` and `words` are the sped-up files; never speed up a rendered reel.
4. **Head.** `RM/measure_head.py cut.mp4 -o head.json --grid frames/` (on the sped-up cut); write `reel_config.json` (`head`:
   left/top/right/chin in source pixels, from the grid frame; see `examples/reel_config-test-reel.json`).
5. **Plan.** `plan.json` from the actual speech (see `examples/plan-test-reel.json`): `shots` (type + word anchor, hard cuts), one
   `scene` per split/visual shot (kind, bg `light|dark|accent`, texts and numbers the speaker says, every item with an `at` word
   anchor), `cta`, `accent_words`, `repeats_ok`. The last scene carries `reminder` (code word typed and sent again at the end).
   Scene kinds: `hook`, `terminal`, `code_sea`, `toggle`, `app`, `agent_chat`, `confirm`, `files`, `workspace`, `cta_comment`, `dm`,
   `x10`, the optional `follow_card`, `chips`, `logo_pop`, and the `hc_*` kinds. Anchors match a word exactly inside `after`/`before`
   windows. Ad reel: add the `rhythm` and `captions` blocks of `examples/ads/rhythm-ads-smooth.json` to `reel_config.json`. Argon step 3.
6. **Build.** `RM/reel.py build --cut … --words … --plan … --config … --head … --project build/reel`. Exit 1 prints every violation
   (`band`, `seam`, `clipped`, `face`, `zone`, `overflow`, `overlap`, `static`, `rhythm`, `repeat`, …). Fix the plan, do not relax a
   rule. `hyperframes snapshot --at …` shows frames: text sticking out of a card is not always a gate hit.
7. **Render.** `RM/reel.py render --project build/reel -o out/reel_raw.mp4` (`--workers 3`), then
   `ffmpeg -i out/reel_raw.mp4 -c:v libx264 -crf 23 -c:a copy out/reel.mp4`. Render in the foreground: `hyperframes render` is
   cancelled when its parent shell exits.
8. **Check the render.** `RM/reel.py check --project build/reel --cut cut.mp4 --render out/reel.mp4 --out out/`: shot types and
   shares on the frames, first-frame coverage, static stretches, graphics in 1520–1920, every caption on its real frame (seam,
   clipped, interface zone, face), repeated takes, SSIM sync of full-screen speaker shots, contact sheets (a frame every 0.5 s, every
   0.25 s in the last 6 s). A reel that fails is not handed over.
9. **Hook and loudness (ad reels).** Input: the render of step 7 (`out/reel.mp4`). It is already on the sped-up timeline, so
   nothing is sped up again and times are never re-calculated: `base`, `still` and patch `t` in the cards are seconds of that
   file. Write `cards.json` after `examples/hook-cards.example.json` (`video` is the file name inside `--input`), then drafts
   (`hook-draft-N.mp4/.png`):

   ```bash
   .venv/bin/python scripts/hook_card_drafts.py --cards cards.json --input out --out out/hooks
   ```

   Show them to the author. After their yes, the same command with `--final` writes `out/hooks/<name>-final.mp4`: the static
   hook over the opening split and audio at -14 LUFS / -1 dBTP. Other reels: loudness by hand
   (`references/style-and-delivery.md`). Argon step 4 on the final.
10. **Look at the frames yourself** (every list and split, the hook at 0 s, the ending and 2.5 s before it), then hand over with the
    report of `references/style-and-delivery.md` «Verification before done». Publishing only on the author's word for this reel.

## Files

```
scripts/transcribe.py         recognise speech (faster-whisper, local) -> words.raw.json
scripts/cut_takes.py          raw take + keep.json (source ranges) -> cut.mp4 (+ .map.json with removed source ranges)
scripts/takes.py              repeated-take detector over words.json (near-duplicate sentences, repeated n-grams, restart echo)
scripts/proofread.py          words -> editable text file -> corrected words.json (single-word fixes only)
scripts/speed_first.py        x1.4 of the frozen cut before the graphics + words (and plan seconds) re-timed /1.4
scripts/measure_head.py       head and face boxes over time -> head.json (+ grid frames)
scripts/reel.py               build (plan + gate + lint + check) | render | check
scripts/reel_plan.py          plan: shots, scenes, call to action, rhythm rules; every time is a word anchor
scripts/scene_base.py         stylesheet and the scene builder `SB`; `lint_fonts`
scripts/scenes.py             the canon scene builders + optional dynamics kinds; `decor_problems`, `spelling_problems`
scripts/scenes_hc.py          `hc_*` scenes from a component library; scripts/ui_kit.py adapts its CSS
scripts/smooth.py             smoothness pass over every GSAP tween of the page
scripts/build_composition.py  page generator: one base video, scenes, captions, transitions
scripts/find_logo.py          brand logo lookup: assets/logos/ru -> thesvg -> Simple Icons (pinned), SVG sanitizer, cache
scripts/measure_boxes.mjs     real boxes in headless Chrome (puppeteer-core from the HyperFrames install)
scripts/prerender_gate.py     zones, captions vs seam/face, rhythm, static, text >= 32 px (code >= 40), contrast 4.5:1, ending, light share, repeats
scripts/render_checks.py      pure frame checks; scripts/postrender_check.py decodes the render, runs them, writes contact sheets + postcheck.json
scripts/hook_card_drafts.py   static hook card (drafts, --final with loudness); split_frames.py, hook_card_layer.mjs – its helpers
scripts/argon_review.py       step review by a video-capable model through OpenRouter (optional)
scripts/{geometry,faces,analysis,reel_captions,reel_config}.py   pure logic, covered by tests/
assets/brand-logos/           Claude / Codex marks for the hook (trademarks of their owners)
assets/logos/ru/              russian-brand-logos@139ac28 vendored (136 SVG, brands.json, NOTICE.md); assets/logos/cache/ – fetched logos (git-ignored)
examples/                     keep, words, plan and config of a test reel; examples/ads/ – the ads config block
references/                   canon and rules (see above)
tests/                        pytest, offline
```

Tests: `python -m pytest tests` from this folder (offline; a few tests need `ffmpeg`, Chrome tests skip without HyperFrames).
