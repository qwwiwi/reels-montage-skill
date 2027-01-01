---
name: minimal-montage
description: >-
  Minimal montage of a vertical talking-head video for reels and stories: the video starts right on the first word, a light
  title above the head (optional logo row), minimal white captions without boxes, the original sound, 1080x1920 mp4. Use for
  «add captions and a title», «trim the start», and in Russian: «минималистичный монтаж», «сторис с субтитрами», «рилс с
  заголовком», «субтитры как в сторис», «обрежь начало», or when the user sends a raw selfie recording for a reel or story.
---

# minimal-montage

The everyday style: one light title, short captions, nothing else. No B-roll, no zooms, no music, no plates. Animation,
cut takes and UI mock-ups are a different job – the `reel-montage` skill of this repository.

Paths below are relative to this skill's folder (`skills/minimal-montage/`).

## Requirements

- `ffmpeg` + `ffprobe`, Python 3.10+ and `pip install -r requirements.txt` (Pillow; faster-whisper for transcription;
  OpenCV below version 5 to find the head).
- A font with Cyrillic. Found by itself on macOS (Helvetica Neue, Arial) and Linux (DejaVu, Liberation, Noto, then
  fontconfig); otherwise `--font /path/to/Bold.ttf` (`--font-medium` for logo labels).
- Transcription, one of:
  - `--engine local` (default): faster-whisper on this computer, no key; the model is downloaded once. A weak computer can
    take `--model small`.
  - `--engine groq`: the audio is sent to Groq Whisper. Key in `GROQ_API_KEY` or `--groq-key-file <path>`; it is never printed.
  - `--transcript words.json`: a ready file `{"words": [{"word": "...", "start": 0.5, "end": 0.9}]}` (the output of
    `reel-montage/scripts/transcribe.py` works too).

## Example

`bash examples/demo.sh [folder]` makes a 6 s test clip and edits it with a ready transcript (`examples/demo-words.json`):
`folder/demo-montage.mp4` (default `out/demo/`). No key and no speech model needed.

## Run

```bash
python3 scripts/montage.py --input raw.mov --out story.mp4 \
  --title 'Первая строка заголовка\nвторая строка' \
  --logo ../reel-montage/assets/brand-logos/codex.png=Codex
```

Key flags:

- `--trim auto|<sec>` – auto = first word start − 0.25 s (opens right on the first word, cuts clicks and silence). Give
  seconds when the recogniser misses the first word.
- `--head-top-px auto|<px>` – y of the top of the head in the 1080x1920 frame. auto = face boxes on 5 frames, the highest
  wins; without OpenCV or a face it is 514 and a warning. If a review frame shows the title on the forehead, measure the
  head top on a frame and pass it.
- `--title` – `\n` breaks the line by hand; lines wider than the frame wrap. Empty = no header.
- `--logo FILE[=LABEL]` – a PNG or WEBP logo with an optional label in a row under the title; repeatable. Use a brand's
  logo only to name the brand the speaker talks about.
- `--captions on|off`, `--caption-weight bold|medium`, `--caption-case lower|keep` (lower keeps acronyms like AI),
  `--max-words 3`.
- `--fix heard=correct` (repeatable) or `--fixes-file fixes.json` – known mis-hearings, one word per fix; punctuation
  is kept.
- `--workdir` – `tr.json`, PNG overlays and review frames (default `<out>_work/`). A `tr.json` made from the same input
  file is reused, so a re-run after a fix does not transcribe again. Delete it to transcribe anew.
- `--review-frames N` – exports N frames (the first at 0.1 s) for the visual check.

## Steps

1. Take the original recording, not a copy compressed by a messenger. HDR video (the iPhone default) is not converted:
   record with HDR off, or check the colours (the script warns).
2. Run `montage.py` with the author's title, word for word.
3. Read the words in `tr.json`: names, product words and code words are often mis-heard. Add `--fix` for each and re-run.
4. Open the review frames: at 0.1 s the speech starts at once; the title is above the head; captions are 1–2 short
   readable lines with correct spelling.
5. Fix and re-run until the frames are clean, then show the author the mp4 and one frame.
6. Post only after the author's explicit yes for this exact video.

## Rules

- The title sits ABOVE the head, never on the forehead or the face (header bottom = head top − 24 px). If it does not fit,
  the script stops without rendering and says how many pixels to save: shorten the title or drop the logo row (or give
  the right `--head-top-px` when the head was found wrong).
- The video starts right on the first word: no silence, tongue clicks or hesitation sounds.
- Captions: white, tight tracking, soft shadow only – no box, no stroke, no colour plates, no emoji. Lower third, about
  3 words per chunk, broken on punctuation.
- The header stays for the whole video. The speaker's own sound – no music, no denoise unless asked.
- Do not invent the title or the call to action – use the author's words.
- Look at the review frames every time; a log line is not a visual check.

## Check list

- [ ] Output 1080x1920, H.264 + AAC, duration = source − trim.
- [ ] Frame at 0.1 s: the speaker is already talking (or about to, within 0.25 s).
- [ ] Title above the head on every review frame, not under the top of the app interface.
- [ ] Captions: words match the speech, fixes applied, acronyms upper-case.
- [ ] Sound present and in sync.
