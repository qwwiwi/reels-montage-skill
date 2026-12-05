"""Brand logos: the vendored Russian library, find_logo.py (lookup, sanitizer, fetch + cache, fuzzy guard), logo chips in hc_* scenes."""

import base64
import json
import logging
import re
import socket
from pathlib import Path

import pytest

import find_logo as fl
import scenes
from reel_plan import Scene
from scene_base import SceneContext, lint_fonts
from scenes_hc import LIME

RU = fl.RU_DIR

SVG_OK = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><title>X</title><path d="M0 0h24v24H0z"/></svg>'


def _no_network(url: str) -> bytes:
    raise AssertionError(f"network used: {url}")


class FakeNet:
    """Serves a tiny thesvg index, a Simple Icons index and their SVG files; records every URL asked for."""

    def __init__(self, svgs: dict[str, str] | None = None) -> None:
        self.calls: list[str] = []
        thesvg = [
            {"slug": "claude", "title": "Claude", "aliases": [], "hex": "D97757", "license": "CC0-1.0",
             "variants": {"default": "/icons/claude/default.svg", "mono": "/icons/claude/mono.svg"}},
            {"slug": "scopus", "title": "Scopus", "aliases": [], "hex": "E9711C", "license": "CC0-1.0",
             "variants": {"default": "/icons/scopus/default.svg", "mono": "/icons/scopus/mono.svg"}},
            {"slug": "evil", "title": "Evil", "aliases": [], "license": "MIT", "variants": {"default": "/icons/evil/default.svg"}},
        ]
        simple = [{"title": "Notion", "hex": "000000", "source": "https://www.notion.so"}]
        self.files = {
            fl.THESVG_INDEX_URL: json.dumps(thesvg),
            fl.SIMPLE_ICONS_INDEX_URL: json.dumps(simple),
            f"{fl.THESVG_RAW}/public/icons/claude/mono.svg": SVG_OK,
            f"{fl.THESVG_RAW}/public/icons/scopus/mono.svg": SVG_OK,
            f"{fl.THESVG_RAW}/public/icons/evil/default.svg":
                '<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"><path d="M0 0h1v1z"/></svg>',
            f"{fl.SIMPLE_ICONS_CDN}/icons/notion.svg": SVG_OK,
            **(svgs or {}),
        }

    def __call__(self, url: str) -> bytes:
        self.calls.append(url)
        if url not in self.files:
            raise fl.LogoError(f"404 {url}")
        return self.files[url].encode("utf-8")


# ---- Russian library ---------------------------------------------------------------------------

@pytest.mark.parametrize(("query", "path"), [
    ("Яндекс", "search/yandex"), ("yandex", "search/yandex"), ("ВКонтакте", "social/vk"), ("vk", "social/vk"),
    ("GigaChat", "ai/gigachat"), ("ГигаЧат", "ai/gigachat"), ("Одноклассники", "social/odnoklassniki"), ("ai/marusia", "ai/marusia"),
    # aliases the library has no name for: the old bank name and the assistant without «AI»
    ("Tinkoff", "bank/tbank"), ("Тинькофф", "bank/tbank"), ("Алиса", "ai/alice"),
])
def test_ru_lookup_by_russian_and_latin_name(tmp_path: Path, query: str, path: str) -> None:
    logo = fl.find_logo(query, fetch=_no_network, cache_dir=tmp_path)
    assert logo.source == "ru" and logo.exact
    assert logo.path == RU / "logos" / f"{path}.svg"


def test_ru_library_is_vendored_whole_and_every_logo_passes_the_sanitizer() -> None:
    files = sorted((RU / "logos").rglob("*.svg"))
    assert len(files) == 136
    assert (RU / "brands.json").is_file() and (RU / "NOTICE.md").is_file()
    for f in files:
        fl.sanitize_svg(f.read_text(encoding="utf-8"))


# ---- sanitizer ---------------------------------------------------------------------------------

@pytest.mark.parametrize("bad", [
    '<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)"><path d="M0 0"/></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><path onclick="x()" d="M0 0"/></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"><use xlink:href="https://evil.example/a.svg#x"/></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><image href="//evil.example/p.png"/></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><a href="javascript:alert(1)"><path d="M0 0"/></a></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><image href="data:image/svg+xml;base64,AAAA"/></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><style>@import url(https://evil.example/x.css);</style></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><path style="fill:url(https://evil.example/f)" d="M0 0"/></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><foreignObject><div/></foreignObject></svg>',
    '<!DOCTYPE svg [<!ENTITY a "aaaa">]><svg xmlns="http://www.w3.org/2000/svg">&a;</svg>',
    '<html><body/></html>',
    # review of the branch: processing instructions, attribute animation, CSS escapes and image-set
    '<?xml-stylesheet href="http://evil.example/x.css"?><svg xmlns="http://www.w3.org/2000/svg"/>',
    '<svg xmlns="http://www.w3.org/2000/svg"><a><set attributeName="href" to="http://evil.example/"/><path d="M0 0"/></a></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><a><animate attributeName="href" values="http://evil.example/"/></a></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><style>rect{background:u\\72l(http://evil.example/x)}</style></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><style>@\\69mport "http://evil.example/x.css";</style></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><path style="fill:image-set(&quot;http://evil.example/x&quot; 1x)" d="M0 0"/></svg>',
    'not xml at all',
    # Codex review of the sanitizer: url( in any case or with whitespace in a paint attribute, CSS after a child of <style>
    '<svg xmlns="http://www.w3.org/2000/svg"><path fill="URL(https://evil.example/f)" d="M0 0"/></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><path fill="Url (https://evil.example/f)" d="M0 0"/></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><path stroke="u\\72l(https://evil.example/f)" d="M0 0"/></svg>',
    '<svg xmlns="http://www.w3.org/2000/svg"><style>rect{fill:red}<x/>rect{fill:url(https://evil.example/f)}</style></svg>',
])
def test_sanitizer_rejects_scripts_handlers_and_external_references(bad: str) -> None:
    with pytest.raises(fl.LogoError):
        fl.sanitize_svg(bad)


def test_sanitizer_keeps_local_references_and_embedded_rasters() -> None:
    ok = ('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"><defs><linearGradient id="g"/></defs>'
          '<path fill="url(#g)" d="M0 0"/><use xlink:href="#g"/><image href="data:image/png;base64,iVBORw0KGgo="/></svg>')
    assert fl.sanitize_svg(ok) == ok


def test_http_get_does_not_follow_redirects() -> None:
    """Only the pinned URL is fetched: a redirect to another host, commit or version is an error, the target is never asked."""
    import http.server
    import threading

    hits: list[str] = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 (http.server API)
            hits.append(self.path)
            if self.path == "/pinned.svg":
                self.send_response(302)
                self.send_header("Location", "/moved.svg")
                self.end_headers()
                return
            self.send_response(200)
            self.end_headers()
            self.wfile.write(SVG_OK.encode("utf-8"))

        def log_message(self, *args: object) -> None:
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with pytest.raises(fl.LogoError, match="redirect"):
            fl.http_get(f"http://127.0.0.1:{server.server_address[1]}/pinned.svg")
    finally:
        server.shutdown()
        server.server_close()
    assert hits == ["/pinned.svg"]


# ---- remote sources, cache, fuzzy guard ----------------------------------------------------------

def test_english_brand_comes_from_thesvg_is_cached_and_served_offline_next_time(tmp_path: Path) -> None:
    net = FakeNet()
    logo = fl.find_logo("Claude", fetch=net, cache_dir=tmp_path)
    assert logo.source == "thesvg" and logo.slug == "claude" and logo.exact and logo.licence == "CC0-1.0"
    assert logo.path.parent == tmp_path and logo.path.read_text(encoding="utf-8") == SVG_OK
    meta = json.loads(logo.path.with_suffix(".json").read_text(encoding="utf-8"))
    assert meta["url"] == f"{fl.THESVG_RAW}/public/icons/claude/mono.svg" and meta["licence"] == "CC0-1.0"
    again = fl.find_logo("claude", fetch=_no_network, cache_dir=tmp_path)
    assert again.path == logo.path
    assert fl.local_logo("Claude", cache_dir=tmp_path).path == logo.path


def test_simple_icons_is_the_fallback_when_thesvg_has_no_such_brand(tmp_path: Path) -> None:
    logo = fl.find_logo("Notion", fetch=FakeNet(), cache_dir=tmp_path)
    assert logo.source == "simple-icons" and logo.slug == "notion" and logo.licence == "CC0-1.0"


def test_fetched_svg_with_a_handler_is_refused_and_not_cached(tmp_path: Path) -> None:
    with pytest.raises(fl.LogoError):
        fl.find_logo("evil", fetch=FakeNet(), cache_dir=tmp_path)
    assert not list(tmp_path.glob("*.svg"))


def test_fuzzy_match_needs_consent_and_warns(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    with pytest.raises(fl.LogoError, match="scopus"):          # the known trap: «opus» is not «scopus»
        fl.find_logo("opus", fetch=FakeNet(), cache_dir=tmp_path)
    with caplog.at_level(logging.WARNING, logger="find_logo"):
        logo = fl.find_logo("opus", fetch=FakeNet(), cache_dir=tmp_path, allow_fuzzy=True)
    assert logo.slug == "scopus" and not logo.exact
    assert any("fuzzy" in r.message and "opus" in r.message and "scopus" in r.message for r in caplog.records)


def test_a_fuzzy_pick_does_not_become_an_exact_cache_hit(tmp_path: Path) -> None:
    fl.find_logo("opus", fetch=FakeNet(), cache_dir=tmp_path, allow_fuzzy=True)
    with pytest.raises(fl.LogoError, match="scopus"):
        fl.find_logo("opus", fetch=FakeNet(), cache_dir=tmp_path)
    with pytest.raises(fl.LogoError):
        fl.local_logo("opus", cache_dir=tmp_path)
    assert fl.local_logo("scopus", cache_dir=tmp_path).slug == "scopus"


def test_missing_mono_variant_is_cached_once(tmp_path: Path) -> None:
    net = FakeNet({f"{fl.THESVG_RAW}/public/icons/openai/default.svg": SVG_OK})
    net.files[fl.THESVG_INDEX_URL] = json.dumps([{"slug": "openai", "title": "OpenAI", "license": "brand-use",
                                                  "variants": {"default": "/icons/openai/default.svg"}}])
    first = fl.find_logo("OpenAI", fetch=net, cache_dir=tmp_path)
    assert first.variant == "default"
    again = fl.find_logo("OpenAI", fetch=_no_network, cache_dir=tmp_path)
    assert again.path == first.path


def test_a_corrupt_sidecar_does_not_break_the_cache(tmp_path: Path) -> None:
    (tmp_path / "x-y-mono.svg").write_text(SVG_OK, encoding="utf-8")
    (tmp_path / "x-y-mono.json").write_text(json.dumps({"source": "elsewhere", "slug": "y", "queries": ["y"]}), encoding="utf-8")
    assert fl.local_logo("Яндекс", cache_dir=tmp_path).source == "ru"
    fl.local_logo("y", cache_dir=tmp_path)          # an unknown source sorts last instead of crashing


def test_fuzzy_ru_match_warns_without_network(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING, logger="find_logo"):
        logo = fl.find_logo("Яндекс Маркт", fetch=_no_network, cache_dir=tmp_path, allow_fuzzy=True, offline=True)
    assert logo.path == RU / "logos" / "market" / "yandexmarket.svg" and not logo.exact
    assert any("fuzzy" in r.message for r in caplog.records)


def test_cli_prints_the_path_and_copies_into_out(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert fl.main(["Яндекс", "--out", str(tmp_path / "out"), "--cache-dir", str(tmp_path / "c"), "--offline"]) == 0
    printed = Path(capsys.readouterr().out.strip())
    assert printed == tmp_path / "out" / "yandex.svg" and printed.read_bytes() == (RU / "logos" / "search" / "yandex.svg").read_bytes()
    assert fl.main(["opus-nothing-like-it", "--cache-dir", str(tmp_path / "c"), "--offline"]) == 1


# ---- mono rendition --------------------------------------------------------------------------------

def test_mono_rendition_knocks_out_white_parts_of_a_badge() -> None:
    src = (RU / "logos" / "search" / "yandex.svg").read_text(encoding="utf-8")       # red square, white letter
    mono = fl.mono_svg(src)
    fills = re.findall(r'fill="([^"]+)"', mono)
    assert "#FC3F1D" not in fills and "#fff" in fills and "#000" in fills


def test_mono_rendition_counts_the_default_black_as_colour() -> None:
    # thesvg notion/default.svg: a white body under an outline that inherits the SVG default black
    src = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><path fill="#FFF" d="M0 0h10v10H0z"/>'
           '<g><path d="M0 0h10v1H0z"/></g></svg>')
    mono = fl.mono_svg(src)
    assert 'fill="#000"' in mono                    # the white body is cut out, not a solid blob
    assert mono.startswith("<svg") and 'fill="#fff"' in mono.split(">", 1)[0]     # the inherited black shows


def test_mono_rendition_leaves_masks_alone() -> None:
    src = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><mask id="m"><rect fill="white" width="10" height="10"/></mask>'
           '<path fill="#E30613" mask="url(#m)" d="M0 0h10v10H0z"/></svg>')
    mono = fl.mono_svg(src)
    assert '<rect fill="white"' in mono and 'fill="#fff" mask=' in mono


def test_mono_rendition_keeps_an_all_white_logo_visible() -> None:
    mono = fl.mono_svg('<svg xmlns="http://www.w3.org/2000/svg"><path fill="#FFFFFF" d="M0 0h1v1z"/></svg>')
    assert 'fill="#000"' not in mono and 'fill="#fff"' in mono


# ---- logo chips in hc_* scenes ----------------------------------------------------------------------

def _build(kind: str, data: dict):  # noqa: ANN202
    sc = Scene(0, 0, kind, "dark", 10.0, 14.0, dict(data))
    return scenes.build_scene(sc, data.get("_full", False), SceneContext())


def _logo_tags(html: str) -> list[str]:
    return re.findall(r'<(?:i|img) class="x-logo"[^>]*>', html)


def test_hc_services_rows_render_logo_chips_mono_and_brand() -> None:
    data = {"items": [{"text": "Поиск", "at": 10.5, "logos": ["Яндекс"]},
                      {"text": "Нейросети", "at": 11.5, "logos": ["gigachat", {"brand": "marusia", "tone": "brand"}]}]}
    built = _build("hc_services", data)
    tags = _logo_tags(built.html)
    assert len(tags) == 3
    mono = [t for t in tags if t.startswith("<i ")]
    assert len(mono) == 2
    for t in mono:
        assert "background:currentColor" in t and "mask-mode:luminance" in t and "data:image/svg+xml;base64," in t
        assert LIME.lower() not in t.lower()
    uri = re.search(r"url\('data:image/svg\+xml;base64,([^']+)'\)", mono[0]).group(1)
    assert 'fill="#000"' in base64.b64decode(uri).decode("utf-8")          # the mono rendition, not the red original
    brand = next(t for t in tags if t.startswith("<img "))
    assert 'data-logo="ai/marusia"' in brand and 'alt="Маруся"' in brand
    assert lint_fonts(built.html) == []


def test_hc_hub_nodes_and_chips_render_logo_chips() -> None:
    data = dict(scenes.HC_EXAMPLES["hc_hub"])
    data["nodes"] = [{**data["nodes"][0], "logos": ["yandex"]}, data["nodes"][1]]
    data["chips"] = [{**data["chips"][0], "logos": ["vk"]}, data["chips"][1]]
    built = _build("hc_hub", data)
    assert [re.search(r'data-logo="([^"]+)"', t).group(1) for t in _logo_tags(built.html)] == ["search/yandex", "social/vk"]


def test_raster_logo_cannot_be_masked_and_keeps_its_colours_on_a_paper_tile() -> None:
    from scenes_hc import PAPER
    built = _build("hc_services", {"items": [{"text": "Голос", "at": 10.5, "logos": ["marusia"]}]})
    tags = _logo_tags(built.html)
    assert len(tags) == 1 and tags[0].startswith("<img ") and 'data-tone="brand"' in tags[0]     # marusia embeds a PNG
    assert f"background:{PAPER}" in tags[0]


def test_scene_without_logos_is_unchanged() -> None:
    assert _logo_tags(_build("hc_services", scenes.HC_EXAMPLES["hc_services"]).html) == []


def test_unknown_logo_fails_the_build_with_a_hint(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fl, "CACHE_DIR", tmp_path)
    with pytest.raises(ValueError, match="find_logo.py"):
        _build("hc_services", {"items": [{"text": "Поиск", "at": 10.5, "logos": ["no-such-brand-xyz"]}]})


def test_bad_tone_is_refused() -> None:
    with pytest.raises(ValueError, match="tone"):
        _build("hc_services", {"items": [{"text": "Поиск", "at": 10.5, "logos": [{"brand": "yandex", "tone": "lime"}]}]})


# ---- live network (skipped offline) -----------------------------------------------------------------

def _online() -> bool:
    try:
        socket.create_connection(("raw.githubusercontent.com", 443), timeout=3).close()
        socket.create_connection(("cdn.jsdelivr.net", 443), timeout=3).close()
        return True
    except OSError:
        return False


@pytest.mark.skipif(not _online(), reason="offline")
def test_live_fetch_from_pinned_sources(tmp_path: Path) -> None:
    claude = fl.find_logo("Claude", cache_dir=tmp_path)
    assert claude.source == "thesvg" and claude.exact and "<svg" in claude.path.read_text(encoding="utf-8")
    anthropic = fl.find_logo("anthropic", cache_dir=tmp_path, sources=("simple-icons",))
    assert anthropic.source == "simple-icons" and anthropic.exact
