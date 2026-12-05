# Rules worth repeating and known limits

## Rules worth repeating

- Look at the render, not only at the checks: `scripts`-built contact sheets (frame every 0.5 s) and a few frames at full size; then ask a reviewer with fresh context for a score against the references and iterate on the weakest scenes (this job: 7/10 → fixes → re-render, twice).

- Judge size and palette by eye on a phone-sized frame, not only by the lint: open 3–4 frames at full size (a terminal, a code card, the ending) and ask «can I read this at arm's length?». The px thresholds are a floor (32 / 40 px), not a target; the v3 lint passed at 28 px while the reviewer called the cards unreadable.
- Filler is not content: a block that could stay unchanged in another scene is decoration and goes. If a full-screen scene feels empty, enlarge the main mock-up or add a second element that belongs to the phrase (a counter, a status that flips, a result panel, a progress bar).
- The ending is the call to action: type the code word early (≥ 2.5 s before the last frame at 10 cps), make it the largest text of the visual half, keep the pointer and every badge away from it, and look at the last frame and the frame 2.5 s earlier (`contact-sheet-ending.jpg`) before handing over.
- Render in the foreground or with a detached job: `hyperframes render` is cancelled when its parent shell exits (`render_cancelled_parent_exited` in `render.log`).
- Hook whole from frame 0: the first scene is on screen, **sharp**, at the first frame (`card_in(sharp=True)`; other scenes settle from a blur, never from opacity 0), and the first caption words are solid at t = 0. The cut lands on a card, not on an empty panel.
- Fill the frame: a full-screen visual is built for the strip y 130–1280 (card height ≈ 1110), a split visual for y 140–750; if a scene has less content, enlarge type and cards, do not leave a band.
- Smooth beats busy (02.12.2026): one move at a time, text holds long enough to read; the pointer, typing and pulses
  below are removed or softened by `smooth.py` on the page. The canon's «new state every 1.5 s» (rule 3) still runs in the gate.
- Scenes are built for motion, not for stills: a pointer that travels and clicks, typing with a caret, counters, toggles, a highlight bar. Between two states never more than 1.5 s; check the render with the contact sheet (frame every 0.5 s) and `longest_static_s` in `postcheck.json`.
- Code that scrolls out of a window: show a line only while it lies fully inside (per-line opacity sets); lines half-hidden under an opaque bar are what `hyperframes check` reports as `text_occluded`.
- Environment without network: `UV_OFFLINE=1 uv venv --python 3.12 .venv && UV_OFFLINE=1 uv pip install --offline -r requirements.txt` and `npm install --offline` in this folder work from the local caches.
- Typing is char-by-char reveal and counters are stacked values switched on a schedule: plain tweens, no GSAP callbacks (seeking a paused timeline suppresses them). Animate transforms/opacity, not `left`/`top` (HyperFrames lint refuses).
- Text on screen is what the author said (numbers, names, terms) plus neutral interface chrome; do not invent claims, handles or statistics. Skeleton rows stand in for other people's messages.
- Anchors are words of the cut; the recogniser's word times are within about ±0.15 s of the audio on this take (measured against silence boundaries), so never anchor a card to a time shorter than that.
- Every fact from this build that contradicts the canon is a finding: write it down next to the canon (`references/canon.md`), with the frame that shows it.

## Known limits

- A full-screen visual leaves y ≈ 1460–1920 empty under the caption (Instagram's interface zone, nothing of ours may live there). The empty-band check therefore scans y 115–1520, as the canon rule 11 always said; the old scan to y 1920 was only satisfied by the v3 filler blocks.
- The light share is measured on the left edge strip of the visual rows (gray level > 192); the orange accent background (≈ 145) counts as «not light» by design.
- Contrast is computed at the end of the timeline (`progress(1)`), so text that is faded out at the end or in the middle of a transition is judged only by eye.
- Face detection is a Haar cascade: it jitters by tens of pixels (median-smoothed) and sees only frontal faces.
- The source of the test reel is a close-up (chin at y ≈ 1500): the split shows a 960 px slice (face at the bottom of the frame, inside y 1520–1920 – unavoidable in a 50/50 split), and full-screen speaker captions sit above the head.
- `hyperframes check` reports a contrast hit for a caption word caught mid-fade (expected: captions fade in by canon); the driver fails only on runtime errors. `text_occluded` no longer appears (code lines are shown only while fully inside their window).
- Sound is not generated (no music, no effects); the audio track is the cut's, bit-identical in samples (correlation 1.0).
- Chrome measurement needs `puppeteer-core` from the global HyperFrames install and Chrome at `CHROME_PATH` or the macOS default.
