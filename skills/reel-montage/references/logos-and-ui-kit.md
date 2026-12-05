# Logos and the component kit

## Scenes from a component library (`hc_*`, optional)

The `hc_*` kinds build the visuals from an HTML component library instead of the hand-drawn scenes. The library is **not bundled**:
bring your own folder with `components/<name>.html` files named as in the table below (each with its own `<style>`). Copy the library next to `reel_config.json` and name it in the config: `"ui_kit": "html-components"` (a folder inside the reel folder with
`components/`; nothing is downloaded). Then:

- the page and the captions use the kit's Inter Tight (its woff2 files are copied into the project; the gate checks that this family loaded);
- every `hc_*` scene reads its component's `<style>` from the kit and adapts it (`scripts/ui_kit.py`): `@media` blocks dropped, foreign classes
  renamed to `x-<name>` (no clash with the reel's `.card`/`.btn`), all px x2.2, type floors 32 px (text) / 40 px (monospace); the markup uses the
  component's own classes, so the look is the library's (paper cards, thin line, soft shadow, dark card, lime as a marker only);
- set `colours` in the config to the kit's tokens (dark `#15150F`, paper `#FAF8F2`, ink `#24251E`, accent and signal `#D4FF00`) so captions and
  the scene background match; keep every scene on `bg: dark` (lime is never a large background).

| Kind | Component | Use |
|---|---|---|
| `hc_services` | `landing-feature-list` | services the author names: rows switch to the dark active state, the panel types the service (`mode: multi` keeps rows on); `hook: true` for frame 0; `logos` on a row (see «Логотипы брендов») |
| `hc_event` | `landing-banner-waitlist` | an announcement: lime banner, dark banner with the date typed, the time counting up as the big number, a button pressed |
| `hc_links` | `landing-banner-waitlist` | «links below»: lime banner with an arrow pointing down, the stream banner, the comment block with its prompt typed |
| `hc_cta` | `landing-banner-waitlist` | the ending: code word typed 128 px into the comment field (`data-role="codeword"`), «Отправить» pressed, lime badge; carries `reminder` |
| `hc_steps` | `diagram-steps-flow` | named steps switch to the hot state one by one; a result row whose bar fills and status flips |
| `hc_delta` | `kpi-big-delta` | one big marker number counting up, the phrase typed, the bar filling to the lime dot |
| `hc_growth` | `slide-before-after` | the «стало» panel whose ticked list fills, the number strip whose cells pop |
| `hc_meter` | `data-meter` | a headline with a marker word and meters that fill and flip their value |
| `hc_audience` | `landing-audience-grid` | audience cards; the addressed one turns into the hot card |
| `hc_hub` | `diagram-hub-service` | hub and rays in HTML (large text): services around the specialist, the lime «you» node joins; `logos` on a node or a chip |

Plans use these kinds like any other scene kind (`{"shot": 2, "kind": "hc_services", "bg": "dark", "items": [...]}`). All canon gates apply unchanged; `_keep_alive` adds a soft pulse to any gap between states longer than 1.2 s.

## Логотипы брендов (brand logos)

A row of `hc_services`, a node or a chip of `hc_hub` may carry the logos of the brands the author names, Russian and English-language ones.

**Sources and licences**

| Source | What | Where | Licence of the files | Pinned at |
|---|---|---|---|---|
| [russian-brand-logos](https://github.com/arturablyazov5-glitch/russian-brand-logos) | 136 Russian brands (`logos/<category>/<slug>.svg`) | vendored: `assets/logos/ru/` (+ `brands.json`, `NOTICE.md`) | MIT covers the repository code only; **the logos are trademarks of their owners**, no licence granted (`assets/logos/ru/NOTICE.md`) | commit `139ac28` |
| [glincker/thesvg](https://github.com/glincker/thesvg) | ~7 900 brands, variants `default` / `mono` | fetched on demand into `assets/logos/cache/` | repository MIT; **per icon** the `license` field of `src/data/icons.json` (e.g. `CC0-1.0`, `MIT`, `brand-use`), written to the cache sidecar | commit `926287a24607a7e814514e2b99dc6742551a3cf1` |
| [Simple Icons](https://github.com/simple-icons/simple-icons) via jsdelivr | ~3 400 one-colour brand icons (fallback) | fetched on demand into `assets/logos/cache/` | CC0-1.0 unless the icon's `license` in `data/simple-icons.json` says otherwise (written to the sidecar) | npm `16.36.0` |

**Trademarks.** Every logo is a trademark of its owner. Use it only to name the brand the author actually talks about (nominative use):
no endorsement or partnership implied, no logo as decoration or as our own mark, no change to the mark itself (no redrawing, cropping,
stretching, recolouring parts, effects). The only change allowed is the one-colour rendition below. A rights holder's removal request wins.

**Find a logo** (before the build; the build itself never downloads):

```
python3 scripts/find_logo.py "Яндекс"            # Russian library: by slug or by the Russian / Latin name
python3 scripts/find_logo.py Claude              # thesvg, then Simple Icons; cached in assets/logos/cache/
python3 scripts/find_logo.py OpenAI --variant default --out build/logos
```

It prints the path of the SVG (stdout) and the source, licence and URL (stderr). Order: exact name in `assets/logos/ru`, the cache, thesvg,
Simple Icons. With no exact name anywhere it lists the closest ones and **fails**; `--allow-fuzzy` takes the first one with a warning – check
it is the same brand (known trap: «opus» → «scopus»). `--offline`: Russian library and cache only. Every SVG passes `sanitize_svg` (refused:
`<script>`, `<foreignObject>`, `on*=` handlers, an `href` to anything but a local `#id` or an embedded PNG/JPEG/GIF/WebP, `javascript:`,
CSS `@import` / `url()` to outside, DOCTYPE / entities); a refused file is not cached.

**Put logos in a scene**: `logos` on the row / node / chip – a brand name or `{"brand": …, "tone": "brand"}`:

```json
{"shot": 2, "kind": "hc_services", "bg": "dark", "items": [
  {"text": "Поиск", "at": {"word": "поиск"}, "logos": ["Яндекс"]},
  {"text": "Нейросети", "at": {"word": "нейросети"}, "logos": ["gigachat", {"brand": "claude", "tone": "brand"}]}]}
```

- `tone: mono` (default): the mark's silhouette in the text colour of its row – ink on paper, paper on the dark card (CSS luminance mask
  over `currentColor`; white parts of a badge are cut out). Never lime: lime stays the marker of the number, not a logo fill.
- `tone: brand`: the original colours on a small paper tile (a black mark stays visible on the dark card). A logo with a bitmap inside
  (`ai/marusia`, `insurance/sravni`) cannot become a silhouette and is always shown this way.
- Scenes resolve names offline (Russian library + cache): a logo not found fails the build with «run scripts/find_logo.py … first». The SVG
  is inlined as a data URI, 56–72 px next to the row text. Look at the frame: a wide wordmark in a square chip may read small.
- `assets/logos/cache/` is git-ignored: an English-language logo exists only on the machine that fetched it. On a fresh checkout run
  `find_logo.py` for every brand of the plan before `reel.py build`. A pick taken with `--allow-fuzzy` is cached under its own slug and
  title only, so the build never turns the mistyped name into that logo silently.
