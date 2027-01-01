# Style, hook, safe zones, loudness, delivery

Style points for every reel. Ad reels add the full canon of `ads-canon.md`, which wins over the hold times of
item 3 here (panels ≥ 2.5 s, captions in phrases of 3–5 words ≥ 1 s, fills ≥ 1.2 s, no full-screen graphics under 3 s).

## 1. Speed-up x1.4 right after the cut, BEFORE the graphics

Speed up the plain video after the cut, then build the animated montage on the sped-up video: then it is not jerky.

Order: cut (jump cuts between phrases done, no graphics) → verify → **x1.4** (`setpts=PTS/1.4` + `atempo=1.4`, pitch kept;
`scripts/speed_first.py`) → words re-timed `/1.4` (recognised and proofread on the unsped cut; `speed_first.py` divides the times –
the recogniser hears sped-up speech worse) → `measure_head.py` on the sped-up cut → plan, captions, scenes and the hook built **on
the sped-up video at normal animation speed** → loudness -14 LUFS / -1 dBTP.
**Finished graphics are never sped up**, and nothing is sped up twice (`speed_first.py` refuses words already re-timed).

## 2. A big STATIC written hook on the first screen

From frame 0 the top half (split scene) shows the hook, the talking video is below it; the hook stays static for the whole opening
split (~1.5–3 s of the sped-up timeline), then the reel goes on unchanged.

- **Style:** our own hook card (warm paper cards, dark grid, lime marker), **not** white plates over the video. **STATIC**: no
  animation, no pop-in, no typing, no fade – whole and sharp on frame 0. Placed **right under the 14 % safe zone** (card block from
  y 276), the talking video below; no caption over it.
- **Three parts, always:**
  1. **Real COLOURED brand logo(s)** next to the tool names (Claude in its coral `#D97757`, `claude-symbol.svg`; Codex in its own
     blue-violet, `codex.png`), files from `assets/brand-logos`, copied as is – **never drawn, never monochrome**. Two tools – two logos.
  2. **Big headline starting with the tool name**: «Claude …», «Codex …», «Claude Code …», «AI-агенты …»; one line, ~84 px, in a paper
     card with the logo(s).
  3. **2–4 concrete numbered action points** (lime number circles): infinitive verbs, what the viewer will do («Выбрать папку»,
     «Описать порядок», «Проверить результат»); each fits one line; they never repeat the headline.
- **Bottom bar**: a paper bar with the logo(s), a short name and a **lime chip** on the right («за вечер»).
- **No empty strips, no half-empty cards**: the block fills the top half from the safe zone down to the seam.
- Ad-safe: no income or money promise, nothing negative about the viewer.
- **Order of work:** draft frames (PNG + a 4 s clip per reel) go to the author **before** `--final`; the final only after
  the author accepts them.
- **Tool:** `scripts/hook_card_drafts.py` – input is the reel rendered on the sped-up cut; drafts by default
  (`hook-draft-N.mp4/.png`), `--final` for the full reel: hook layer over the opening split (at most 3 s), **no speed-up** in
  either mode, and in the final two `loudnorm` passes (-14 LUFS, true peak ≤ -1 dBTP; the encode targets -1.5
  because AAC adds ~0.1 dB). The hook texts and video names live in the `--cards` JSON file (`examples/hook-cards.example.json`): write your own.
- Check: frames at 0 / 0.2 / 1 s, the middle and the end of the final; the hook whole from frame 0, logos in colour, no clipped text,
  no black frames (`blackdetect`), length = sped-up cut length, loudness measured again on the final.

## 3. Smooth animation

Full recipe: `smooth-recipe.md`. In short: entry 0.4 s ease-out, state change ≥ 0.25 s, exit ≥ 0.25 s, one move at a time, text
held long enough to read; no springs, blur, shakes, pulses, pointer or char-by-char typing.

## 4. No dates in evergreen ads

Ads are used again later: no day, month, weekday or date range of a practicum, stream or event – not on cards, CTA plates, bars,
captions or end cards. Write «Практикум», «Ближайший практикум», «Эфиры» without a date. A date in the speech is cut on whole words
with its captions only if the sentence stays natural; otherwise it stays and is reported with its time stamps. Before handing over
an ad: look at every CTA frame for a date.

## Choosing the hook

The first 2–3 seconds must carry the promise: the thing the viewer gets if they stay. Work from the transcript.

1. Mark the phrases that state a result, a surprise, a number or a question the rest of the reel answers.
2. **Prefer a real spoken sentence** at the front: the author's own voice, in sync with the picture. A whole sentence that ends
   cleanly and lasts about 2–4 s; cut on a pause, not inside a word.
3. The promise must be paid later in the same reel. Do not lift a line the reel never delivers, and do not take footage from another
   take to repair a weak start.
4. The written hook card (item 2) carries the promise on screen; it is written from what the reel really shows.

## Reels safe zones (1080x1920)

Instagram's interface covers parts of the frame:

- nothing of ours **above y 115** (top 6 %); hook cards start at y 276 (under the 14 % zone);
- **never anything in y 1520–1920** (nick, post caption, sound – always covered);
- the right column (about x 950–1080, y 1080–1720: like / comment / share) stays free of text and important details; on a
  full-screen visual a caption line keeps 17 characters for that reason.
- Check it on a rendered frame, not by arithmetic. Zone overlay for a frame:
  `ffmpeg -y -i frame.jpg -vf "drawbox=x=0:y=114:w=iw:h=3:color=red@0.9:t=fill,drawbox=x=0:y=1520:w=iw:h=400:color=red@0.3:t=fill" zones.jpg`

## Duration freeze

The length measured right after the cut is the length of the reel; the speed-up has its own number (`old / 1.4`, printed by
`speed_first.py`). Captions, graphics, the hook and loudness must not change it: check the final with
`ffprobe -v error -show_entries format=duration -of csv=p=0 final.mp4` (tolerance 0.15 s). A frozen number measured on the real file
catches a lost or duplicated piece early (a 60 → 30 fps conversion once left the video a frame longer than its sound).

## Loudness

Deliver at **-14 LUFS, true peak -1 dBTP**, 48 kHz. Ad reels get it from `hook_card_drafts.py --final`; for any other reel do the
same two `loudnorm` passes by hand into a **separate** file (the plain render stays untouched):

```bash
ffmpeg -hide_banner -i reel.mp4 -af loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json -f null - 2>&1 | tail -12   # pass 1: measure
ffmpeg -i reel.mp4 -af "loudnorm=I=-14:TP=-1.5:LRA=11:measured_I=<I>:measured_TP=<TP>:measured_LRA=<LRA>:measured_thresh=<thresh>:offset=<offset>:linear=true" \
       -ar 48000 -c:v copy -c:a aac -b:a 192k reel_loudnorm.mp4                                                 # pass 2: correct
ffmpeg -hide_banner -i reel_loudnorm.mp4 -af ebur128=peak=true -f null - 2>&1 | tail -12                        # measure again
```

- `-ar 48000` is required: `loudnorm` resamples to 192 kHz inside, and without it the AAC comes out at 96 kHz.
- If pass 2 logs «loudnorm used 'dynamic' mode», the loudness may breathe (raw speech has a large gap between peaks and loudness).
  A soft compressor and limiter before both passes helps
  (`acompressor=threshold=0.05:ratio=3:attack=5:release=150:makeup=2,alimiter=limit=0.25:attack=3:release=60:level=disabled`), but on a
  quiet hummy recording it makes the hum louder: decide by ear and re-check the words.

## Verification before «done»

Do not say the reel is ready until all of these hold:

- The repeated-take check passed (`takes.py` → `{"repeats": 0}`), every cut was re-transcribed and read.
- `reel.py build` passed (pre-render gate) and `reel.py check` passed on the render (zero caption/face intersections, zero zone
  violations, ending code word held).
- You looked at the contact sheets and at full-size frames: hook whole at frame 0, every list and split (a word wrapped inside itself
  passes the gate), two or three caption moments, the last frame and the frame 2.5 s before it.
- The reviewer (Argon) reviewed the final and every finding is answered: fixed, or not fixed with a reason.
- Length = the frozen length; loudness -14 ± 1 LUFS, true peak ≤ -1 dBTP, 48 kHz.
- Report: file path, length, what was cut and why, hook choice, the plan (what and when), anything you were unsure about, the frames.

Publishing is a separate step done by the author (or on the author's explicit word for this exact reel). Nothing here publishes.
