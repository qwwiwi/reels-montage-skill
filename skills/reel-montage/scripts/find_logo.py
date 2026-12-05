"""Find a brand logo for a reel: the vendored Russian library first, then thesvg, then Simple Icons (both pinned).

Usage: ``find_logo.py <brand> [--variant mono|default] [--out DIR] [--allow-fuzzy] [--offline]``; prints the path of the SVG.

Order of lookup:
1. ``assets/logos/ru`` (russian-brand-logos@139ac28, vendored): by slug (``yandex``, ``search/yandex``) and by the brand names of
   ``NOTICE.md`` and ``brands.json`` (Russian and Latin, a Russian name also transliterated);
2. glincker/thesvg at a pinned commit (``src/data/icons.json`` as the index, ``public/icons/<slug>/<variant>.svg``);
3. Simple Icons, pinned npm version via jsdelivr (``data/simple-icons.json``, ``icons/<slug>.svg``).

Every source is searched for an exact name first; only when no source has one, the closest names are offered. A close name is
refused unless ``--allow-fuzzy`` is given, and then it is logged as a warning (known trap: «opus» → «scopus»). Every fetched SVG is
checked by ``sanitize_svg`` (no scripts, no ``on*`` handlers, no external references) before it is written to ``assets/logos/cache``
with a ``.json`` sidecar (source, URL, licence). The build of a reel never downloads: scenes resolve logos with ``local_logo``
(Russian library + cache) only.
"""

from __future__ import annotations

import argparse
import base64
import difflib
import json
import logging
import re
import shutil
import sys
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

log = logging.getLogger("find_logo")

SKILL = Path(__file__).resolve().parent.parent
LOGOS_DIR = SKILL / "assets" / "logos"
RU_DIR = LOGOS_DIR / "ru"
CACHE_DIR = LOGOS_DIR / "cache"

THESVG_COMMIT = "926287a24607a7e814514e2b99dc6742551a3cf1"      # glincker/thesvg main of 2026-11-25
THESVG_RAW = f"https://raw.githubusercontent.com/glincker/thesvg/{THESVG_COMMIT}"
THESVG_INDEX_URL = f"{THESVG_RAW}/src/data/icons.json"
SIMPLE_ICONS_VERSION = "16.36.0"
SIMPLE_ICONS_CDN = f"https://cdn.jsdelivr.net/npm/simple-icons@{SIMPLE_ICONS_VERSION}"
SIMPLE_ICONS_INDEX_URL = f"{SIMPLE_ICONS_CDN}/data/simple-icons.json"
SOURCES = ("ru", "thesvg", "simple-icons")
VARIANTS = ("mono", "default")
FUZZY_CUTOFF = 0.7
MAX_SVG_BYTES = 4_000_000          # a few vendored logos embed a PNG
MAX_INDEX_BYTES = 20_000_000

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", XLINK_NS)

Fetch = Callable[[str], bytes]


class LogoError(ValueError):
    """A logo that cannot be found, fetched or trusted."""


@dataclass(frozen=True)
class Candidate:
    """One logo a source offers: its slug, display title, every name it answers to and where its file is."""

    source: str
    slug: str
    title: str
    names: tuple[str, ...]
    licence: str
    file: str = ""                     # ru: path inside RU_DIR/logos
    variants: tuple[tuple[str, str], ...] = ()     # thesvg: (variant, repo path under public/)
    hex: str = ""


@dataclass(frozen=True)
class Logo:
    """A resolved logo file."""

    path: Path
    source: str
    slug: str
    title: str
    licence: str
    url: str
    exact: bool
    variant: str


# ---- names ----------------------------------------------------------------------------------------

_TRANSLIT = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
                     ["a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "y", "k", "l", "m", "n", "o", "p", "r", "s", "t", "u", "f",
                      "kh", "ts", "ch", "sh", "shch", "", "y", "", "e", "yu", "ya"]))


def norm(text: str) -> str:
    """Name key: case-folded, ё as е, accents dropped, only letters and digits (Latin and Cyrillic)."""
    text = unicodedata.normalize("NFKD", text.casefold().replace("ё", "е"))
    text = "".join(c for c in text if not unicodedata.combining(c) or c == "̆")
    text = unicodedata.normalize("NFC", text)
    return re.sub(r"[^0-9a-zа-я]", "", text)


def translit(text: str) -> str:
    """A Russian name in Latin letters (``яндекс`` → ``yandeks``), normalised."""
    return norm("".join(_TRANSLIT.get(c, c) for c in norm(text)))


def _keys(name: str) -> set[str]:
    keys = {norm(name), translit(name)}
    return {k for k in keys if k}


def _strings(value: Any) -> list[str]:
    """Every string inside a JSON value (aliases may be a list or a dict of lists)."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return []


# ---- sanitizer ------------------------------------------------------------------------------------

_BAD_TAGS = {"script", "foreignobject", "iframe", "embed", "object", "audio", "video", "handler", "listener",
             "set", "animate", "animatemotion", "animatetransform", "animatecolor", "discard"}     # animation can rewrite href
_SAFE_DATA = re.compile(r"data:image/(png|jpe?g|gif|webp);base64,", re.I)
_CSS_URL = re.compile(r"url\s*\(\s*['\"]?\s*([^'\")\s]*)", re.I)
_CSS_SUSPECT = re.compile(r"url\s*\(|\\", re.I)          # a url( in any case or spacing, or a CSS escape that could spell one


def _local(name: str) -> str:
    return name.rsplit("}", 1)[-1].casefold()


def _css_problem(css: str) -> str | None:
    low = css.casefold()
    if "\\" in css:
        return "style uses CSS escapes"          # u\72l( / @\69mport would slip past the checks below
    if "@import" in low or "javascript:" in low or "expression(" in low or "image-set(" in low:
        return "style imports, scripts or image-set"
    for target in _CSS_URL.findall(css):
        if not target.startswith("#"):
            return f"style references {target or 'an empty url'}"
    return None


def sanitize_svg(text: str) -> str:
    """Return ``text`` when it is a self-contained SVG; raise ``LogoError`` otherwise.

    Refused: a DOCTYPE or entity, a root that is not ``<svg>``, ``<script>``/``<foreignObject>`` and other active elements, any ``on*``
    attribute, an ``href`` that is not a local ``#id`` or an embedded PNG/JPEG/GIF/WebP, ``javascript:``, CSS ``@import`` or ``url()``
    to anything but a local ``#id``.
    """
    if len(text.encode("utf-8")) > MAX_SVG_BYTES:
        raise LogoError("svg is too large")
    if re.search(r"<!(DOCTYPE|ENTITY)", text, re.I):
        raise LogoError("svg has a DOCTYPE or an entity")
    if re.search(r"<\?(?!xml\s)", text, re.I):
        raise LogoError("svg has a processing instruction")      # e.g. <?xml-stylesheet href=…?>, dropped by the parser but kept in the text
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise LogoError(f"not well-formed svg: {exc}") from exc
    if _local(root.tag) != "svg":
        raise LogoError(f"root element is <{_local(root.tag)}>, not <svg>")
    for el in root.iter():
        tag = _local(el.tag) if isinstance(el.tag, str) else ""
        if tag in _BAD_TAGS:
            raise LogoError(f"svg has <{tag}>")
        if tag == "style" and (problem := _css_problem("".join(el.itertext()))):     # browsers read text after child elements too
            raise LogoError(f"svg <style>: {problem}")
        for name, value in el.attrib.items():
            attr = _local(name)
            if attr.startswith("on"):
                raise LogoError(f"svg has an event handler {attr}=")
            if "javascript:" in value.casefold().replace(" ", ""):
                raise LogoError("svg has a javascript: url")
            if attr == "href" and not (value.startswith("#") or _SAFE_DATA.match(value)):
                raise LogoError(f"svg has an external href {value[:60]!r}")
            if attr == "style" or _CSS_SUSPECT.search(value):
                if problem := _css_problem(value):
                    raise LogoError(f"svg attribute {attr}: {problem}")
    return text


# ---- mono rendition (for a CSS luminance mask) -------------------------------------------------------

_WHITE = {"#fff", "#ffffff", "white", "rgb(255,255,255)", "#ffff", "#ffffffff"}
_NONE = {"none", "transparent", ""}
_PAINT_CSS = re.compile(r"((?:fill|stroke)\s*:\s*)([^;}\"']+)", re.I)
_SHAPES = {"path", "rect", "circle", "ellipse", "polygon", "polyline", "line", "text", "use"}


def has_raster(text: str) -> bool:
    """True when the SVG embeds a bitmap (``<image>``): a mask of it would be a blob, such a logo keeps its colours."""
    return any(_local(str(el.tag)) == "image" for el in ET.fromstring(sanitize_svg(text)).iter())


def _paint(value: str, white_visible: bool) -> str:
    v = value.strip().casefold().replace(" ", "")
    if v in _NONE:
        return value
    if v in _WHITE:
        return "#fff" if white_visible else "#000"
    return "#fff"


def mono_svg(text: str) -> str:
    """The logo as a luminance mask: every painted part white (shown), white parts that sit on colour black (cut out).

    A badge logo (red square, white letter) becomes a square with the letter cut out instead of a solid blob; a logo drawn only in
    white keeps its white visible. Unpainted shapes default to white (the SVG default black would vanish in the mask).
    """
    root = ET.fromstring(sanitize_svg(text))
    paints: list[str] = []

    def walk(el: ET.Element, fill: str) -> None:
        css = {m.group(1).split(":")[0].strip().casefold(): m.group(2) for m in _PAINT_CSS.finditer(el.attrib.get("style", ""))}
        fill = css.get("fill", el.attrib.get("fill", fill))
        if "stroke" in el.attrib or "stroke" in css:
            paints.append(css.get("stroke", el.attrib.get("stroke", "")))
        tag = _local(str(el.tag))
        if tag in _SHAPES:
            paints.append(fill)                       # the effective fill, the SVG default black included
        elif tag == "style" and el.text:
            paints.extend(m.group(2) for m in _PAINT_CSS.finditer(el.text))
        for child in el:
            if _local(str(child.tag)) not in ("defs", "mask", "clippath", "symbol"):
                walk(child, fill)

    walk(root, "#000")
    coloured = [p for p in paints if p.strip().casefold().replace(" ", "") not in _WHITE | _NONE]
    white_visible = not coloured
    implicit_black = "fill" not in root.attrib

    def repaint(el: ET.Element) -> None:
        for attr in ("fill", "stroke", "stop-color", "color"):
            if attr in el.attrib:
                el.set(attr, _paint(el.attrib[attr], white_visible))
        if "style" in el.attrib:
            el.set("style", _PAINT_CSS.sub(lambda m: m.group(1) + _paint(m.group(2), white_visible), el.attrib["style"]))
        if _local(str(el.tag)) == "style" and el.text:
            el.text = _PAINT_CSS.sub(lambda m: m.group(1) + _paint(m.group(2), white_visible), el.text)
        for child in el:
            if _local(str(child.tag)) not in ("mask", "clippath", "pattern"):     # masks keep their own luminance
                repaint(child)

    repaint(root)
    if implicit_black:
        root.set("fill", "#fff")          # shapes without a fill of their own inherit the SVG default black: show them
    return ET.tostring(root, encoding="unicode")


def data_uri(text: str) -> str:
    """``data:image/svg+xml;base64,…`` of an SVG."""
    return "data:image/svg+xml;base64," + base64.b64encode(text.encode("utf-8")).decode("ascii")


# ---- indexes -----------------------------------------------------------------------------------------

def _notice_names(ru_dir: Path) -> dict[str, str]:
    """``category/slug`` → brand name from the rights-holder table of NOTICE.md."""
    names: dict[str, str] = {}
    notice = ru_dir / "NOTICE.md"
    if notice.is_file():
        for m in re.finditer(r"^\|\s*([^|]+?)\s*\|\s*`([a-z0-9-]+/[a-z0-9-]+)`\s*\|", notice.read_text(encoding="utf-8"), re.M):
            names[m.group(2)] = m.group(1)
    return names


def _origin_name(origin: str) -> str:
    """The brand name in a brands.json ``origin`` («Россия — Алиса AI — нейросеть …» → «Алиса AI»)."""
    parts = [p.strip() for p in origin.split("—")]
    if len(parts) < 2:
        return ""
    name = re.split(r",| \(", parts[1])[0]
    return name.strip(" «»\"").replace("«", "").replace("»", "")


RU_ALIASES: dict[str, tuple[str, ...]] = {
    "bank/tbank": ("Тинькофф", "Tinkoff"),       # the bank's name before 2024
    "ai/alice": ("Алиса", "Alice"),              # the library names it «Яндекс Алиса» / «Алиса AI»
}


def ru_index(ru_dir: Path | None = None) -> list[Candidate]:
    """Every logo of the vendored Russian library with its names (slug, NOTICE.md name, brands.json origin name)."""
    ru_dir = ru_dir or RU_DIR
    brands_file = ru_dir / "brands.json"
    brands: dict[str, Any] = json.loads(brands_file.read_text(encoding="utf-8")).get("brands", {}) if brands_file.is_file() else {}
    notice = _notice_names(ru_dir)
    out: list[Candidate] = []
    for svg in sorted((ru_dir / "logos").glob("*/*.svg")):
        key = f"{svg.parent.name}/{svg.stem}"
        title = notice.get(key) or _origin_name(str(brands.get(key, {}).get("origin", ""))) or svg.stem
        names = [key, svg.stem, title, _origin_name(str(brands.get(key, {}).get("origin", ""))), *RU_ALIASES.get(key, ())]
        out.append(Candidate("ru", key, title, tuple(n for n in names if n), "trademark of its owner (see ru/NOTICE.md)", file=f"{key}.svg"))
    return out


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse every redirect: only the pinned URL is fetched, never a host, commit or version it points to."""

    def redirect_request(self, req: urllib.request.Request, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> None:
        raise LogoError(f"cannot fetch {req.full_url}: redirect {code} to {newurl} refused (pinned URLs only)")


_OPENER = urllib.request.build_opener(_NoRedirect())


def http_get(url: str) -> bytes:
    """GET with a timeout, a size cap and no redirects (no credentials, a generic client name)."""
    req = urllib.request.Request(url, headers={"User-Agent": "reel-montage-find-logo/1"})
    try:
        with _OPENER.open(req, timeout=30) as resp:      # noqa: S310 (fixed https hosts)
            body: bytes = resp.read(MAX_INDEX_BYTES + 1)
    except OSError as exc:
        raise LogoError(f"cannot fetch {url}: {exc}") from exc
    if len(body) > MAX_INDEX_BYTES:
        raise LogoError(f"{url} is too large")
    return body


def _cached_json(url: str, name: str, fetch: Fetch, cache_dir: Path) -> Any:
    path = cache_dir / name
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    data = json.loads(fetch(url))
    cache_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


def thesvg_index(fetch: Fetch, cache_dir: Path) -> list[Candidate]:
    """thesvg icons at the pinned commit (index cached as ``index-thesvg-<commit>.json``)."""
    data = _cached_json(THESVG_INDEX_URL, f"index-thesvg-{THESVG_COMMIT[:12]}.json", fetch, cache_dir)
    out = []
    for e in data:
        slug = str(e.get("slug", ""))
        if not re.fullmatch(r"[a-z0-9][a-z0-9._-]*", slug):
            continue
        variants = tuple((str(k), str(v)) for k, v in (e.get("variants") or {}).items() if isinstance(v, str))
        out.append(Candidate("thesvg", slug, str(e.get("title", slug)), (slug, str(e.get("title", "")), *_strings(e.get("aliases"))),
                             str(e.get("license") or "unknown"), variants=variants, hex=str(e.get("hex", ""))))
    return out


def si_slug(title: str) -> str:
    """Simple Icons' slug of a title (``titleToSlug``)."""
    s = title.casefold().replace("+", "plus").replace(".", "dot").replace("&", "and")
    for a, b in (("đ", "d"), ("ħ", "h"), ("ı", "i"), ("ĸ", "k"), ("ŀ", "l"), ("ł", "l"), ("ß", "ss"), ("ŧ", "t")):
        s = s.replace(a, b)
    s = "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", s)


def simple_icons_index(fetch: Fetch, cache_dir: Path) -> list[Candidate]:
    """Simple Icons of the pinned version (index cached as ``index-simple-icons-<version>.json``)."""
    data = _cached_json(SIMPLE_ICONS_INDEX_URL, f"index-simple-icons-{SIMPLE_ICONS_VERSION}.json", fetch, cache_dir)
    out = []
    for e in data:
        title = str(e.get("title", ""))
        slug = str(e.get("slug") or si_slug(title))
        if not re.fullmatch(r"[a-z0-9]+", slug):
            continue
        lic = e.get("license")
        licence = str(lic.get("type")) if isinstance(lic, dict) and lic.get("type") else "CC0-1.0"
        out.append(Candidate("simple-icons", slug, title, (slug, title, *_strings(e.get("aliases"))), licence, hex=str(e.get("hex", ""))))
    return out


# ---- matching ----------------------------------------------------------------------------------------

def _exact(query: str, cands: list[Candidate]) -> Candidate | None:
    q = _keys(query)
    by_slug = [c for c in cands if norm(c.slug.split("/")[-1]) in q or c.slug == query.strip().casefold()]
    if by_slug:
        return by_slug[0]
    for c in cands:
        if any(q & _keys(n) for n in c.names):
            return c
    return None


def _fuzzy(query: str, cands: list[Candidate]) -> list[tuple[float, Candidate, str]]:
    q = norm(query)
    qt = translit(query)
    scored: dict[tuple[str, str], tuple[float, Candidate, str]] = {}
    for c in cands:
        for n in c.names:
            for k in _keys(n):
                r = max(difflib.SequenceMatcher(None, q, k).ratio(), difflib.SequenceMatcher(None, qt, k).ratio())
                key = (c.source, c.slug)
                if r >= FUZZY_CUTOFF and r > scored.get(key, (0.0, c, ""))[0]:
                    scored[key] = (r, c, n)
    return sorted(scored.values(), key=lambda x: (-x[0], SOURCES.index(x[1].source)))


# ---- cache -------------------------------------------------------------------------------------------

def _cache_name(c: Candidate, variant: str) -> str:
    return f"{c.source}-{c.slug}-{variant}.svg"


def _cached_logos(cache_dir: Path) -> list[tuple[Path, dict[str, Any]]]:
    out = []
    for meta_path in sorted(cache_dir.glob("*.json")):
        if meta_path.name.startswith("index-"):
            continue
        svg = meta_path.with_suffix(".svg")
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if svg.is_file() and isinstance(meta, dict):
            out.append((svg, meta))
    return out


def _rank(source: object) -> int:
    return SOURCES.index(source) if source in SOURCES else len(SOURCES)      # a hand-edited sidecar sorts last


def _from_cache(query: str, variant: str, cache_dir: Path, strict: bool = False) -> Logo | None:
    """A cached logo whose slug, title or an exact earlier query is ``query`` (a fuzzy pick is cached under its own names only).

    ``strict``: only a file of ``variant`` or one cached because the source has no ``variant`` (``requested``).
    """
    q = _keys(query)
    hits = [(svg, m) for svg, m in _cached_logos(cache_dir)
            if q & set().union(*(_keys(str(n)) for n in [m.get("slug", ""), m.get("title", ""), *m.get("queries", [])]))]
    if strict:
        hits = [h for h in hits if h[1].get("variant") == variant or variant in h[1].get("requested", [])]
    hits.sort(key=lambda h: (h[1].get("variant") != variant, _rank(h[1].get("source"))))
    if not hits:
        return None
    svg, m = hits[0]
    return Logo(svg, str(m.get("source", "")), str(m.get("slug", "")), str(m.get("title", m.get("slug", ""))), str(m.get("licence", "unknown")),
                str(m.get("url", "")), True, str(m.get("variant", variant)))


def _store(c: Candidate, variant: str, url: str, svg_text: str, query: str | None, cache_dir: Path, requested: str = "") -> Logo:
    """Write the SVG and its sidecar; ``query`` is remembered only for an exact match (``None`` for a fuzzy pick)."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / _cache_name(c, variant)
    path.write_text(svg_text, encoding="utf-8")
    meta_path = path.with_suffix(".json")
    old: dict[str, Any] = {}
    if meta_path.is_file():
        try:
            old = json.loads(meta_path.read_text(encoding="utf-8"))
        except ValueError:
            old = {}
    queries = sorted(set(old.get("queries", [])) | ({query} if query else set()))
    asked = sorted(set(old.get("requested", [])) | {requested or variant})
    meta = {"source": c.source, "slug": c.slug, "title": c.title, "licence": c.licence, "url": url, "variant": variant, "queries": queries,
            "requested": asked}
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return Logo(path, c.source, c.slug, c.title, c.licence, url, True, variant)


def _download(c: Candidate, variant: str, fetch: Fetch) -> tuple[str, str, str]:
    """(url, sanitized svg, variant actually fetched)."""
    if c.source == "thesvg":
        variants = dict(c.variants)
        got = variant if variant in variants else "default"
        if got != variant:
            log.warning("thesvg has no %s variant of %s; using %s (the scene masks it to one colour anyway)", variant, c.slug, got)
        if got not in variants:
            raise LogoError(f"thesvg {c.slug} has no {variant} or default variant")
        rel = variants[got]
        if not re.fullmatch(r"/icons/[a-z0-9._-]+/[a-z0-9._-]+\.svg", rel):
            raise LogoError(f"thesvg {c.slug}: unexpected icon path {rel!r}")
        url = f"{THESVG_RAW}/public{rel}"
        return url, sanitize_svg(fetch(url).decode("utf-8")), got
    url = f"{SIMPLE_ICONS_CDN}/icons/{c.slug}.svg"
    text = sanitize_svg(fetch(url).decode("utf-8"))
    if variant == "default" and re.fullmatch(r"[0-9A-Fa-f]{6}", c.hex):
        text = text.replace("<svg ", f'<svg fill="#{c.hex}" ', 1)          # Simple Icons ships one colour: the brand hex
    return url, text, variant


# ---- public API --------------------------------------------------------------------------------------

def _ru_logo(c: Candidate, ru_dir: Path, exact: bool) -> Logo:
    return Logo(ru_dir / "logos" / c.file, "ru", c.slug, c.title, c.licence, "github.com/arturablyazov5-glitch/russian-brand-logos@139ac28", exact, "default")


def local_logo(brand: str, variant: str = "mono", *, ru_dir: Path | None = None, cache_dir: Path | None = None) -> Logo:
    """Resolve ``brand`` without the network: exact names in the Russian library, then logos already in the cache.

    Raises:
        LogoError: when neither has it (run ``find_logo.py <brand>`` first).
    """
    ru_dir = ru_dir or RU_DIR
    cache_dir = cache_dir if cache_dir is not None else CACHE_DIR
    c = _exact(brand, ru_index(ru_dir))
    if c:
        return _ru_logo(c, ru_dir, True)
    hit = _from_cache(brand, variant, cache_dir)
    if hit:
        return hit
    raise LogoError(f"logo «{brand}» is not in assets/logos/ru nor in the cache; run scripts/find_logo.py {brand!r} first")


def find_logo(brand: str, variant: str = "mono", *, fetch: Fetch = http_get, cache_dir: Path | None = None, ru_dir: Path | None = None,
              allow_fuzzy: bool = False, offline: bool = False, sources: tuple[str, ...] = SOURCES) -> Logo:
    """Find ``brand``: exact name in the Russian library, the cache, thesvg, Simple Icons; then (with consent) the closest name.

    Raises:
        LogoError: no exact match and no consent for a close one, a refused SVG, or a network failure.
    """
    if variant not in VARIANTS:
        raise LogoError(f"variant must be one of {VARIANTS}")
    ru_dir = ru_dir or RU_DIR
    cache_dir = cache_dir if cache_dir is not None else CACHE_DIR
    pools: dict[str, list[Candidate]] = {}
    if "ru" in sources:
        pools["ru"] = ru_index(ru_dir)
        if c := _exact(brand, pools["ru"]):
            return _ru_logo(c, ru_dir, True)
    hit = _from_cache(brand, variant, cache_dir, strict=not offline)
    if hit and hit.source in sources:
        return hit
    if not offline:
        loaders = {"thesvg": thesvg_index, "simple-icons": simple_icons_index}
        for src in ("thesvg", "simple-icons"):
            if src not in sources:
                continue
            pools[src] = loaders[src](fetch, cache_dir)
            if c := _exact(brand, pools[src]):
                url, text, got = _download(c, variant, fetch)
                return _store(c, got, url, text, brand, cache_dir, requested=variant)
    close = _fuzzy(brand, [c for pool in pools.values() for c in pool])
    if not close:
        raise LogoError(f"no logo for «{brand}» in {', '.join(pools) or 'any source'}")
    listed = ", ".join(f"{c.slug} ({c.source}, «{n}», {r:.2f})" for r, c, n in close[:5])
    if not allow_fuzzy:
        raise LogoError(f"no exact logo for «{brand}»; closest: {listed}. Use the exact name, or --allow-fuzzy if the first one is that brand")
    r, c, n = close[0]
    log.warning("fuzzy match: «%s» → %s (%s, «%s», %.2f) – check it is the same brand; other candidates: %s", brand, c.slug, c.source, n, r, listed)
    if c.source == "ru":
        return _ru_logo(c, ru_dir, False)
    url, text, got = _download(c, variant, fetch)
    logo = _store(c, got, url, text, None, cache_dir, requested=variant)
    return Logo(logo.path, logo.source, logo.slug, logo.title, logo.licence, logo.url, False, got)


def main(argv: list[str] | None = None) -> int:
    """CLI: print the path of the logo (stdout); notes and warnings go to stderr."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("brand")
    ap.add_argument("--variant", choices=VARIANTS, default="mono")
    ap.add_argument("--out", type=Path, help="copy the SVG into this folder and print that path")
    ap.add_argument("--allow-fuzzy", action="store_true", help="accept the closest name when there is no exact one (warns)")
    ap.add_argument("--offline", action="store_true", help="Russian library and cache only")
    ap.add_argument("--cache-dir", type=Path, default=None, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stderr)
    try:
        logo = find_logo(args.brand, args.variant, cache_dir=args.cache_dir, allow_fuzzy=args.allow_fuzzy, offline=args.offline)
    except LogoError as exc:
        log.error("%s", exc)
        return 1
    path = logo.path
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        path = args.out / f"{logo.slug.split('/')[-1]}{'' if logo.source == 'ru' else '-' + logo.variant}.svg"
        shutil.copyfile(logo.path, path)
    log.info("%s %s «%s» – licence: %s – %s", logo.source, logo.slug, logo.title, logo.licence, logo.url)
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
