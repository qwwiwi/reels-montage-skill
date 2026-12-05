# Рекламные рилсы – утверждённый канон (02.12.2026)

The author approved the pass-3 ad reels on 02.12.2026 and asked to fix every rule we made in the skill. For an **ad reel** (Meta ads, CTA to a free practicum/stream) the rules below are the canon; the
config blocks that switch them on are in the two subsections after this list. Build steps 1–9 of «Workflow» in `SKILL.md` stay as they are.

**Order and format**

1. **Hook v6** on the opening split: static card under the safe zone, coloured logos + headline starting with the tool name +
   2–4 numbered points + lime chip; drafts to the author before the full render (canon rule 7).
2. **x1.4 before the graphics** (`speed_first.py`, plan seconds /1.4 with `--plan`); everything is built on the sped-up cut,
   the render is never sped up.
3. **Meta-safe text**: no prices, income, money savings, guaranteed results or negative statements about the viewer – cut them
   on whole words in the cut, never on screen (Argon step 1).
4. **No dates** of a practicum/stream anywhere on screen («Практикум · бесплатно», «Эфиры · бесплатно»); a date in the speech is
   cut only if the sentence stays natural.
5. **Ending**: the canon reminder carries the offer word «БЕСПЛАТНО» instead of a code word (`cta.word`), shown whole
   (`cps` 22, no typing) ≥ 2.5 s before the end; the CTA is one split to the last frame; «Ссылка ниже» on screen ≥ 2 s
6. **Loudness -14 LUFS / -1 dBTP** (two `loudnorm` passes, encode at -1.5) on the final only, via
   `hook_card_drafts.py --final` – replaces «audio untouched» of «Known limits» for ads (`style-and-delivery.md` «Loudness»).
7. **Safe zone**: hook cards from y 276 (under the 14 % zone), nothing above y 115 or in y 1520–1920; on a full-screen
   visual the caption line keeps 17 characters (Instagram's button column on the right) (canon rules 7 and 9).
8. **Logos** are real files, never drawn: scenes via `find_logo.py` (assets/logos/ru → thesvg → Simple Icons, pinned), the hook
   from `assets/brand-logos`, coloured.

**Smoothness (Argon's recipe, `smooth-recipe.md`)**

9. **smooth.py on every tween**: entry 0.4 s `power3.out`, state change ≥ 0.25 s, exit ≥ 0.25 s; no springs, blur, shake,
   pulses, mouse pointer/click rings or char-by-char typing (a line appears whole); one animation at a time.
10. **Smoothness over canon 2/3**: `rhythm` profile `ads-smooth` – runs of one shot type up to 16 s, no share ranges, static up
    to 5 s, speaker «breath» 2.5–8 s or none, 10–12 shots per reel instead of 14–23 (subsection below).
11. **Soft transition 0.38 s** at every cut between different shots (speaker wipes, scenes dissolve); the hook layer dissolves
    with it (`--hook-end … --fade 0.38`).
12. **Calm scenes**: no dark inversion of a paper card, no big «01→02→03» numbers, counters show the spoken value, pops are fades;
    a list spoken fast is shown whole with the current row highlighted.

**Pass 3 (Argon on pass 2: 7/6/6/6/7, cause – captions)**

13. **Captions in phrases**: 3–5 words, the whole phrase at once, each on screen ≥ 1 s, fade in/out 0.14 s, one plate per line
    over the speaker so the box width is fixed; up to 20 characters / 4 words per line over split and speaker; the hook shot keeps
    the canon captions. Tails < 1 s before a cut: move the cut by a word.
14. **Panels ≥ 2.5 s** before the next one replaces it (`read_min_s`); every shot between hook and ending ≥ 2.5 s where the
    speech allows (`min_shot_s`).
15. **Slow fills**: a bar or slider fill ≥ 1.2 s with `power2.out` (`anim_min_s`).
16. **No full-screen graphics shorter than 3 s** (`full_visual_min_s`): hold it ≥ 3 s or use a **split instead** of a short
    full-screen insert, so the speaker stays visible.
17. **List rows**: 50–54 px in a split, 64–76 px full screen; width is estimated with **wide capitals** (0.7 em, others
    0.58 em, 150 px for number and padding); a long word shrinks the row's font, never a break **inside a word** (no logo in the
    row if it would break; if a split still breaks it, show the list full screen ≥ 3 s, e.g. a list of «AGENTS.md / CLAUDE.md» held 4.2 s).
18. **Look at the frames before handing over**: the gate passes text that wraps inside a word; open the frames of every list
    and every split (a split once showed «CLAUDE.m/d», found only by eye). Argon reviews each step.

**Which rule wins**

- The author's hard rules win over everything: a caption never covers the face, nothing in y 1520–1920, on-screen text is what the
  author said.
- For ad reels this section wins over the general canon: rules 2 and 3 (type change every ~3 s, new state every 1.5 s, 1.5 s still
  checks), rule 6 (word-by-word accumulating captions → phrases), rule 8 (comment code word → «БЕСПЛАТНО» + «Ссылка ниже»), rule 10's 1.5 s plate
  (→ 2.5 s), «audio untouched» (→ -14 LUFS), and `smooth-recipe.md` hold times (→ items 13–16 here).
- Everything else of the canon applies to ads unchanged (50/50 split, text ≥ 32 px, contrast 4.5:1, no empty band, no filler,
  spelling, hook frame 0 sharp). A reel that is not an ad builds by the general canon: no `rhythm`/`captions` block in its config.

**Known gaps, next pass (Argon, open)**

- Hold the final graphic state about 1 s before a cut (no change in the last ~1 s of a shot) – not yet a rule in the plan or gate.
- Hook start cards last 1.5–1.8 s on the sped-up timeline; Argon asks for 2.5–3 s – waits for the author's decision, the hook is not changed until then.
- Argon also asked to lower captions above the speaker's head – kept by the canon and «never on the face» until the author decides.

## Config of the ads profile: smoothness over canon 2/3 (02.12.2026)

The author on the ad reels: «слишком дёрганое… переделать анимацию, чтобы не было дёргано». For these reels smoothness outranks canon
rules 2 and 3 (type change every ~3 s, a new state every 1.5 s) and the 1.5 s «still» checks. This is a **per-project override in
`reel_config.json`**, never a change of the canon: a config without a `rhythm` block builds and checks exactly as before.

```json
"rhythm": {"profile": "ads-smooth", "max_run_s": 12.0, "speaker_min_s": 2.5, "speaker_max_s": 8.0, "check_shares": false,
           "max_static_s": 5.0, "min_shot_s": 2.0, "transition_s": 0.38, "calm_scenes": true}
```

(the block for the ads: `examples/ads/rhythm-ads-smooth.json`). What it changes (`reel_config.Rhythm`):

| Field | Effect | Where |
|---|---|---|
| `max_run_s`, `speaker_min_s`/`speaker_max_s`, `check_shares` | longer runs of one type, a speaker breath of 2.5-8 s, no share ranges | `reel_plan.rhythm_problems(…, rhythm)`, gate |
| `min_shot_s` | every shot between the hook and the ending lasts at least this long: merge a 1.1-1.5 s shot into a neighbour | `rhythm_problems` |
| `max_static_s` | the static limit of the plan and of the render | `prerender_gate.plan_violations`, `postrender_check` (from `reel-meta.json`) |
| `transition_s` | soft transition at every cut between different shots: the speaker wipes between the split slice and the full frame, the outgoing scene dissolves (its clip gets a tail), the incoming one fades in on top; the hook layer of the final dissolves with it (`hook_card_drafts.py --final --hook-end … --fade …`) | `build_composition.transition_lines`; the windows go to `reel-meta.json` and the post-render check skips them (layout, coverage, sync) |
| `calm_scenes` | no dark inversion of a paper row/step/card (sand tint + dark border + lime number instead), no big flipping «01→02→03» number, counters show the spoken value, pops are fades, a text panel replaces the previous one only after it was read (0.25 s per word + 0.6 s, min 1.5 s; `what: ""` lights a row without a panel) – a panel too short to read fails the gate (`read`) | `scenes_hc`, `scene_base.SB.calm` / `pop`, `panel_schedule` |

Plans for such a reel: shots of ≥ 2.5 s where the speech allows, no speaker insert under 2.5 s (merge it into the split), a list
spoken fast is shown whole with a highlight, «Ссылка ниже» (the ending's badge) on screen ≥ 2 s, the ending one split to the last frame.
The hook scene keeps its look (the static hook card is drawn from it).

## Config of the ads profile, pass 3

Argon on pass 2: 7/6/6/6/7, the dominant cause was the captions. At x1.4 the canon flashes changed every
200-300 ms and the speaker plates changed width with every word. The ads config adds a `captions` block and four rhythm fields:

```json
"captions": {"mode": "phrase", "phrase_min_words": 3, "phrase_max_words": 5, "phrase_min_s": 1.0, "phrase_fade": 0.14,
             "phrase_max_chars": 20, "phrase_words_per_line": 4, "phrase_max_lag": 0.3},
"rhythm": {…, "max_run_s": 16.0, "min_shot_s": 2.5, "read_min_s": 2.5, "anim_min_s": 1.2, "full_visual_min_s": 3.0}
```

| Field | Effect | Where |
|---|---|---|
| `captions.mode: "phrase"` | every shot after the hook shows a whole phrase at once (no word-by-word fade). The split is chosen by dynamic programming: on screen ≥ `phrase_min_s` (heaviest cost), 3-5 words, break on a sentence end, comma or pause. The box fades in and out in `phrase_fade` (lines marked ` // keep`, the smoothing pass leaves them); over the speaker one plate per line (`.cap.pl.ph .ln`), so the box keeps its width. Over a split or the speaker a line holds up to 20 characters / 4 words (≈ 860 px of 60 px uppercase); the visual's band keeps the canon 17 (button column). A phrase may come up ≤ `phrase_max_lag` after its first word so the previous one stays 1 s. The hook shot keeps the canon flashes | `reel_captions._phrases`, `_phrase_groups`, `build_composition.caption_html`, `check_groups(…, style)` |
| `read_min_s` 2.5 | a text panel stays at least 2.5 s before the next one replaces it | `panel_schedule` |
| `anim_min_s` 1.2 | a bar or slider fill (`width`/`left` tween) lasts ≥ 1.2 s and lands with `power2.out` | `smooth.smooth_lines(…, anim_min_s)` |
| `full_visual_min_s` 3.0 | a full-screen visual hiding the speaker for < 3 s fails the gate: hold it or make it a split | `rhythm_problems` |

Caption phrases still under 1 s are tails right before a cut where the speech is too dense for two lines; move the cut by a
word in the plan if one of them matters.
