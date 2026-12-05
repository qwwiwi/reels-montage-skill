# Smoothness recipe

Written after the author found the first ad reels «too jerky: elements twitch too hard and too fast, not always clear». The
video reviewer (Argon) watched the finals and proposed the recipe; the montage model implemented it in `scripts/smooth.py`.
Numbers are seconds the viewer sees (the graphics are built on the sped-up cut, see `style-and-delivery.md` item 1).

- **Entry** of a card or element **0.35–0.45 s** (0.4), fade + slide 15–30 px, **cubic/quart ease-out** (`power3.out`), no overshoot.
- **Exit 0.2–0.25 s**, opacity only.
- **State change** inside a card (tab, highlight, colour) **0.25–0.3 s** soft fade; bars and sliders ease-in-out, one way
  (ads: fills ≥ 1.2 s with `power2.out`).
- **Text holds still:** a short plate (1–3 words) **≥ 1.5 s**, a list of 3–4 points or a scheme **≥ 2.5–3 s**, a tab switch **≥ 1 s**.
- **At most one animation at a time** in the graphics (captions not counted); full-screen speaker inserts **≥ 2.5 s** or none.
- **Never:** shake, punch-zoom and pulses, springs (`back` / `elastic` / `bounce`), blur-in and zoom-blur, char-by-char typing with a
  block caret (the line appears whole), the mouse pointer and click rings (the row highlights itself), big white cards inverting to
  black, big «01 → 02 → 03» numbers next to an already numbered list.
- A list spoken fast is shown whole, with the current row highlighted.

Enforced: `scripts/smooth.py` rewrites every tween of the page at one place (`build_composition`): springs, blur, minimum durations,
yoyo pulses, typing, pointer hidden. The plan rules (one animation at a time, hold times, insert length) are the plan author's job;
for ad reels the gate checks them through the `rhythm` block (`ads-canon.md`).

The general canon's «new state every 1.5 s» (canon rule 3) still runs in the gate for non-ad reels; for ad reels the `ads-smooth`
profile relaxes it.
