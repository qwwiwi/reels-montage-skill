## Dynamics moves (optional, off by default)

Four moves taken from the analysis of a competitor's reels (we copy mechanics, never the look). A plan or config
without the new fields renders exactly as before; every move has hard limits that fail the build. Each move has a «When» and a «Limits» line: use it only when it
fits the speech, never to fill time. Moves 2, 4, 5, 7, 8, 10 of the research are NOT implemented (no decision yet).

### Follow card (`follow_card`, research move 1)

**What:** a scene of one split or full-screen visual shot: the author's account card, a cursor presses the button and «Подписаться» visibly switches to «Подписки»
(two stacked layers, cross-faded; a green tick pops on the avatar). The speech goes on. It is a light second ask; it does not replace the call to action (code word → message).
**When:** a reel of 35 s or more whose middle has a natural «if this is useful» moment; one card per reel.
**Limits (`reel_plan.follow_problems`, raised by `build_plan`):** at most one per reel; the whole card inside 60–90 % of the runtime; 3.0–4.5 s long;
`flip_at` falls at least 1 s after the card starts and 1 s before it ends; the card ends at least 2 s before the call to action starts (the research prefers 8 s; on a
reel shorter than ≈48 s that leaves no room at 60–90 %, so the hard rule is 2 s and 8 s stays a preference). No follower or post counters, ever (invented or stale).
**Account and avatar come from `reel_config.json`, never from the plan or the code:**

```json
"account": {"handle": "@owner_handle", "display_name": "Имя автора", "avatar": "assets/avatar.png"}
```

`handle` 1–30 letters, digits, dots, underscores (the `@` is optional); `display_name` and `avatar` are optional (no avatar → the first letter of the handle on a disc).
The avatar is a local png/jpg/webp inside the config's folder (relative path; a URL, an absolute path, `..`, a link out of the folder or a missing file is refused); nothing is downloaded. The build copies it to `assets/account/`.
**Plan fragment** (the scene takes the whole shot, so pick a shot of the right length; the scene `bg` is `light|dark|accent` as for any scene):

```json
{"shot": 9, "kind": "follow_card", "bg": "dark", "flip_at": {"word": "разобраться"}}
```

**Gates:** the generic ones – every card, text and the cursor stay in the strip (split y 115–760, full 115–1236), text stays inside its card, no caption meets the card
(`overlap`), text from 32 px (the name line too), a new state at least every 1.5 s (cursor legs, flip, tick, heartbeat on the button). No grey stand-in posts (v4: no decorative placeholders): the full-screen card is filled by a second element of the same phrase, a status line «Вы не подписаны» → «Вы подписаны» that flips with the button.
**Look at in a real render:** the switch reads as a switch (the label changes, not only a colour); the cursor tip is on the button at the click; the caption under the
card is not crowded; the handle fits on one line; the avatar is not stretched.

### Punch word (`punch`, research move 3)

**What:** one key word or a short phrase (1–3 words) in a large size (100–140 px, the running caption is 60 px) instead of the running caption for that moment. The words
come up one at a time as they are spoken, with a spring pop; the running caption is hidden for the window. It adds size to `accent_words` (which adds colour).
**When:** the thesis or the conclusion of the reel, a number or a term the whole reel hangs on. Never a filler word, never to «decorate» a plain phrase.
**Limits (`reel_plan.punch_problems`, raised by `build_plan`):** at most 2 per reel; 1–3 words; each word at most 9 characters (it must fit 800 px at 100 px;
the type size shrinks from 140 to 100 px with length); window 0.4–2.5 s inside ONE shot (a caption never crosses a cut); never in the hook shot (canon 7: caption from
frame 0); every word is spoken at least 0.4 s before the next one (or before the end of the window), so it stays on screen longer than its 0.22 s pop; `words` is exactly the
list of words spoken inside the window, in order (text on screen is the author's speech; a spoken word you did not list would lose its caption and never be shown, so the build refuses it).
**Where it sits:** exactly where the running caption of that shot sits, so the old caption rules apply unchanged (`geometry.caption_slot(..., punch=True)`, `MODE_PUNCH`):
split – bottom 944 above the seam, band y 760–950 (never on the card strip); full-screen visual – top 1300 under the card, inside x 140–940 (clear of the button column);
full-screen speaker – above the head over a plate, never on the face or the chest (the competitor puts it on the chest: we do not). `check_caption` and the `overlap`,
`clipped`, `face` gates treat the punch word like any caption.
**Plan fragment** (top level of `plan.json`, same anchor syntax as everywhere; `to` points at the first word AFTER the window):

```json
"punch": [
  {"from": {"word": "нажимаешь"}, "to": {"word": "и", "after": 24.6}, "words": ["нажимаешь", "Да"]}
]
```

**Look at in a real render:** the word is readable at a glance and does not fight the card; the spring pop is quick (0.22 s); the running caption before and after the window
is not cut mid-word; on a speaker shot the word sits clear above the hair.

### Plus/minus pills and logo tiles (`chips`, `logo_pop`, research move 6)

**What:** two scene kinds for a split or full-screen visual shot. `chips` – a stack of up to four pills with a sign (+ green, – orange, drawn as an en dash) that spring
onto the card at the words the author says. `logo_pop` – up to three tiles with the logo and the name of the services the author names, springing onto the card
the same way. There are no empty slots under them (v4: no decorative placeholders); the pills / tiles grow with their count to fill the card (a full-screen `logo_pop` is a stack of wide rows, logo left, name right), the first one pops at most 0.8 s after the cut (`FIRST_POP_S`), so the cut lands on content (canon rule 4), and the newest one pulses slowly between pops.
**When:** the author lists pros and cons, or names tools one by one. Not for a list the caption already carries word for word, not as filler.
**Limits (`reel_plan.chips_problems`, `logo_problems`, raised by `build_plan`):** per reel at most 2 `chips` scenes and 2 `logo_pop` scenes; 1–4 pills of at most 24 characters
(sign `+`, `-`/`–`/`−` or none); 1–3 tiles with a name of at most 12 characters (it must fit a tile at 32 px); every item has an `at` word anchor inside its shot, the first within 0.8 s of the cut; a new state at least every 1.5 s
(the pops and the slow pulse of the newest pill / tile are the states).
**Logos come only from files the author supplied, never from the network:** `file` is a plain relative name (`claude.svg`, `marks/codex.png`; svg/png/webp/jpg) inside the reel's
assets folder – `assets/` next to `reel_config.json`, or `"assets_dir": "brand"` in the config. A URL, `data:` link, absolute path, `..`, a missing file or a symlink out of the folder
fails the build. The build copies the used files into the project's `assets/logos/`. No logo file, no tile: do not draw a logo by hand and do not take one from `node_modules`.
**Plan fragments:**

```json
{"shot": 4, "kind": "chips", "bg": "dark", "title": "ТЕРМИНАЛ", "items": [
  {"text": "Терминал", "sign": "-", "at": {"word": "терминал", "after": 12.0}},
  {"text": "Не нужен", "sign": "-", "at": {"word": "нужен"}}]}
{"shot": 5, "kind": "logo_pop", "bg": "light", "title": "ПРИЛОЖЕНИЕ", "items": [
  {"name": "Claude", "file": "claude.svg", "at": {"word": "приложение,"}},
  {"name": "Codex", "file": "marks/codex.png", "at": {"word": "любым"}}]}
```

`title` is optional (a title bar on the card). **Gates:** the generic scene gates – every card and text inside the strip and inside its card, no caption over the card (`overlap`),
no text sticking out of its card, the 1.5 s static rule, text from 32 px, contrast 4.5:1 (the + sign is a dark glyph on green). **Look at in a real render:** the pill text is the author's word, not a paraphrase; the logos are sharp and not stretched; a minus
reads as a minus and a plus as a plus; the pops land on the spoken word, not a beat early.

### Punch-in zoom of the speaker (`zoom` on a shot, research move 9)

**What:** a full-screen speaker shot shows the take scaled up (1.05–1.18) about the centre of the face – a hard change of scale on the cut, on a pause between sentences.
It is NOT a slow push-in (canon 9 still forbids those): the scale is set once at the shot start and reset at the next cut.
**When:** a speaker «breath» that carries an emphasis, where a plain return to the same framing would feel flat. Rare: most reels need none.
**Limits (`reel_plan.zoom_problems`, raised by `build_plan`):** only a shot of type `speaker` (a split shows a 960 px slice of the take, so a zoom there is invisible and is
refused; a visual has no speaker); `zoom` is a number from 1.05 to 1.18 (112–115 % reads as a punch, more eats the head room); at most 2 zoomed shots per reel; their starts at least
6 s apart; the shot starts at a sentence boundary – right after a word ending in `. ! ? …` or after a pause of 0.25 s or more; the cut may reach into the previous word by the usual 0.06 s lead at most, never into its middle (`PlanError`). `zoom` 1 or no field = off.
**Gates recomputed for the zoomed crop:** `analysis.analyse` scales the face and head boxes of the shot about the face centre (`geometry.zoom_box`, origin `zoom_origin`), so the
caption slot above the head (bottom = zoomed hair top − 24), the `band` and `face` caption rules and the `overlap` check all use the zoomed boxes. New rules (`geometry.zoom_violations`):
`zoom-ui` – the zoomed chin must stay above y 1520; `zoom-buttons` – the zoomed face must not reach the like / comment / share column (x ≥ 950, y 1080–1720); `zoom-frame` – the zoomed head stays inside x 0–1080 and below y 115. The close-up take of the test reel has its chin at y ≈ 1450–1500,
so there is little room: 1.12 passes, 1.18 fails `zoom-ui`. Hands are not tracked – look at them in the render. After the render, `postrender_check` classifies zoomed frames and
runs the sync check against the cut scaled the same way (`render_checks.zoom_frame`, `reel-meta.json` carries `zoom` and `origin` per shot); it also FAILS when the render of a zoomed shot matches the unzoomed cut clearly better than the zoomed one (`render_checks.zoom_problem`: the planned zoom is not on the render, so the recomputed gates would be wrong).
**Plan fragment** (a field of the shot; the shot starts after «командами.» in the example):

```json
{"from": {"word": "И", "after": 6.0, "before": 7.0}, "type": "speaker", "zoom": 1.12, "note": "breath: «это не для меня»"}
```

**Look at in a real render:** the jump of scale is clean (no half-way frame, no soft edge at the frame border); the face stays centred and not cropped at the chin or the ears; hands and
shoulders are not cut in an ugly place; the caption above the head still clears the hair; the next cut returns to scale 1 without a hop.
