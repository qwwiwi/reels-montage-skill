// Compose the still top half of a hook draft v5 (1080x960 PNG) in headless Chrome.
//
// usage: node hook_card_layer.mjs <spec.json> <out.png>
//
// spec (all coordinates in px of the 1080x960 top half; items are painted in order):
//   {"src": "<patched frame png>", "tile": "<grid tile png, 1080x108>", "phase": 135, "items": [
//     {"kind": "piece", "x": 0, "y": 120, "w": 1080, "h": 658, "toX": 0, "toY": 255},   // crop of src, moved
//     {"kind": "rect", "x": 160, "y": 330, "w": 84, "h": 84, "color": "#FDFBF7"},       // paint over a glyph
//     {"kind": "logo", "file": "<svg/png>", "x": 166, "y": 335, "size": 72, "multiply": true}, // brand file, unaltered
//     {"kind": "card", "x": 60, "y": 276, "w": 960, "h": 150, "text": "Порядок в файлах",
//      "logo": "<file>", "logoSize": 96, "font": 84},                                     // headline card
//     {"kind": "row", "cx": 142, "cy": 492, "d": 80, "n": 1, "x": 212, "text": "Жизнь", "font": 50},  // lime number + point
//     {"kind": "bar", "x": 60, "y": 774, "w": 960, "h": 150, "logos": ["<file>"], "logoSize": 52,
//      "name": "Codex", "chip": "за вечер", "font": 44}]}                              // bottom bar of the example
// A headline card takes "logo" (one file) or "logos" (several, e.g. Claude and Codex); a headline that is too wide
// for its card is set smaller (down to 60 px) and the used size is reported.
// The grid tile repeats from y = phase, so a piece moved by dy keeps the 54 px grid continuous when
// dy = phase (mod 54). Files are inlined as data URIs. The page reports the headline boxes on stdout
// and exits 3 when a headline does not fit its card on one line. "multiply" blends a logo with the card under it:
// the white plate of the Codex app icon becomes the card's paper, the colours stay (use it on paper only).
import { createRequire } from "node:module";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { extname, resolve } from "node:path";

const [, , specArg, outArg] = process.argv;
if (!specArg || !outArg) {
  console.error("usage: node hook_card_layer.mjs <spec.json> <out.png>");
  process.exit(2);
}
const spec = JSON.parse(readFileSync(specArg, "utf8"));
const W = 1080;
const H = 960;

// A rect colour comes from the cards file: only #RRGGBB is accepted, and it is set through the DOM, never as markup.
const fills = spec.items.filter((it) => it.kind === "rect").map((it) => it.color);
const badFill = fills.findIndex((c) => typeof c !== "string" || !/^#[0-9a-fA-F]{6}$/.test(c));
if (badFill >= 0) {
  console.error(`rect colour must be #RRGGBB, got ${JSON.stringify(fills[badFill])}`);
  process.exit(2);
}

const MIME = { ".png": "image/png", ".svg": "image/svg+xml", ".webp": "image/webp" };
const uri = (file) => {
  const mime = MIME[extname(file).toLowerCase()];
  if (!mime) throw new Error(`unsupported image ${file}`);
  return `data:${mime};base64,${readFileSync(file).toString("base64")}`;
};
const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const box = (x, y, w, h) => `left:${x}px;top:${y}px;width:${w}px;height:${h}px;`;

const logoImg = (file, size) =>
  `<img alt="" src="${uri(file)}" style="width:${size}px;height:${size}px;object-fit:contain;flex:none;mix-blend-mode:multiply">`;
const src = uri(spec.src);
const parts = [];
parts.push(`<div style="position:absolute;inset:0;background:url(${uri(spec.tile)}) 0 ${spec.phase}px / ${W}px 108px repeat"></div>`);
let cardNo = 0;
for (const it of spec.items) {
  if (it.kind === "piece") {
    parts.push(`<div style="position:absolute;${box(it.toX, it.toY, it.w, it.h)}background:url(${src}) -${it.x}px -${it.y}px / ${W}px ${H}px no-repeat"></div>`);
  } else if (it.kind === "rect") {
    parts.push(`<div class="fill" style="position:absolute;${box(it.x, it.y, it.w, it.h)}"></div>`);
  } else if (it.kind === "logo") {
    parts.push(`<img alt="" src="${uri(it.file)}" style="position:absolute;${box(it.x, it.y, it.size, it.size)}object-fit:contain${it.multiply ? ";mix-blend-mode:multiply" : ""}">`);
  } else if (it.kind === "card") {
    const files = it.logos ?? [it.logo];
    parts.push(`<div class="hc" id="hc${cardNo++}" style="${box(it.x, it.y, it.w, it.h)}">` +
      `<span class="lg">${files.map((f) => logoImg(f, it.logoSize)).join("")}</span>` +
      `<span class="t" style="font-size:${it.font}px">${esc(it.text)}</span></div>`);
  } else if (it.kind === "row") {
    const r = it.d / 2;
    parts.push(`<div class="num" style="${box(it.cx - r, it.cy - r, it.d, it.d)}font-size:${Math.round(it.d * 0.55)}px">${it.n}</div>`);
    parts.push(`<div class="pt" style="left:${it.x}px;top:${it.cy - it.font}px;height:${2 * it.font}px;font-size:${it.font}px">${esc(it.text)}</div>`);
  } else if (it.kind === "bar") {
    parts.push(`<div class="bar" style="${box(it.x, it.y, it.w, it.h)}">` +
      `<div class="row1"><span class="nm" style="font-size:${it.font}px">${it.logos.map((f) => logoImg(f, it.logoSize)).join("")}` +
      `<span>${esc(it.name)}</span></span><span class="chip" style="font-size:${Math.round(it.font * 0.86)}px">${esc(it.chip)}</span></div>` +
      `<div class="line"></div></div>`);
  } else {
    throw new Error(`unknown item kind ${it.kind}`);
  }
}

// The card look matches the paper cards of the scenes: paper #FDFBF7, a 2 px #D8D7CF line, radius 28,
// a dark soft shadow under the card, ink #24251E. Inter Tight is not installed here, so the headline uses the
// system grotesque at the same weight and a tight tracking.
const html = `<!doctype html><html><head><meta charset="utf-8"><style>
  html, body { margin:0; width:${W}px; height:${H}px; background:#12130B; overflow:hidden; }
  .hc { position:absolute; box-sizing:border-box; background:#FDFBF7; border:2px solid #D8D7CF; border-radius:28px;
        box-shadow:0 10px 22px rgba(0,0,0,.45); display:flex; align-items:center; gap:24px; padding:0 44px;
        font-family:-apple-system, "SF Pro Display", system-ui, sans-serif; color:#24251E;
        -webkit-font-smoothing:antialiased; }
  .hc .t { font-weight:700; letter-spacing:-0.035em; line-height:1; white-space:nowrap; }
  .hc .lg, .bar .nm { display:flex; align-items:center; gap:14px; flex:none; }
  .num { position:absolute; box-sizing:border-box; border-radius:50%; background:#D1FD00; color:#12130B;
         display:flex; align-items:center; justify-content:center; font-family:-apple-system, system-ui, sans-serif;
         font-weight:600; }
  .pt { position:absolute; display:flex; align-items:center; white-space:nowrap; color:#FAFAF5; font-weight:700;
        letter-spacing:-0.03em; font-family:-apple-system, "SF Pro Display", system-ui, sans-serif;
        -webkit-font-smoothing:antialiased; }
  .bar { position:absolute; box-sizing:border-box; background:#FDFBF7; border:2px solid #D8D7CF; border-radius:28px;
         box-shadow:0 10px 22px rgba(0,0,0,.45); padding:30px 44px 0; color:#24251E;
         font-family:-apple-system, "SF Pro Display", system-ui, sans-serif; -webkit-font-smoothing:antialiased; }
  .bar .row1 { display:flex; align-items:center; justify-content:space-between; height:56px; }
  .bar .nm { font-weight:700; letter-spacing:-0.03em; }
  .bar .chip { background:#D1FD00; border-radius:10px; padding:4px 14px; font-weight:800; letter-spacing:-0.02em;
               white-space:nowrap; }
  .bar .line { margin-top:20px; height:11px; border-radius:6px; background:#23221B; }
</style></head><body>${parts.join("")}</body></html>`;

const globalRoot = execFileSync("npm", ["root", "-g"], { encoding: "utf8" }).trim();
const require = createRequire(resolve(globalRoot, "hyperframes", "package.json"));
const puppeteer = require("puppeteer-core");
const chrome = process.env.CHROME_PATH || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";

const browser = await puppeteer.launch({ executablePath: chrome, headless: true, args: ["--no-sandbox", "--force-color-profile=srgb"] });
try {
  const page = await browser.newPage();
  await page.setViewport({ width: W, height: H, deviceScaleFactor: 1 });
  await page.setContent(html, { waitUntil: "load" });
  await page.evaluate(async () => { await document.fonts.ready; });
  await page.evaluate((colours) => {
    document.querySelectorAll(".fill").forEach((el, i) => { el.style.backgroundColor = colours[i]; });
  }, fills);
  // A headline wider than its card is set smaller, down to 60 px.
  await page.evaluate(() => {
    for (const el of document.querySelectorAll(".hc")) {
      const t = el.querySelector(".t");
      let size = parseFloat(t.style.fontSize);
      while (size > 60 && t.getBoundingClientRect().right > el.getBoundingClientRect().right - 30) {
        size -= 2;
        t.style.fontSize = `${size}px`;
      }
    }
  });
  const report = await page.evaluate(() => {
    const broken = [...document.images].filter((i) => !i.complete || i.naturalWidth === 0).length;
    const cards = [...document.querySelectorAll(".hc")].map((el) => {
      const r = el.getBoundingClientRect();
      const t = el.querySelector(".t").getBoundingClientRect();
      return { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height),
               textRight: Math.round(t.right), font: parseFloat(el.querySelector(".t").style.fontSize),
               fits: t.right <= r.right - 30 && t.height <= r.height };
    });
    const points = [...document.querySelectorAll(".pt")].map((el) => Math.round(el.getBoundingClientRect().right));
    const bars = [...document.querySelectorAll(".bar")].map((el) => {
      const nm = el.querySelector(".nm").getBoundingClientRect();
      const chip = el.querySelector(".chip").getBoundingClientRect();
      return { nameRight: Math.round(nm.right), chipLeft: Math.round(chip.left), fits: nm.right + 24 <= chip.left };
    });
    return { broken, cards, points, bars };
  });
  console.log(JSON.stringify(report));
  if (report.broken > 0 || report.cards.some((c) => !c.fits) || report.points.some((r) => r > W - 60) ||
      report.bars.some((b) => !b.fits)) process.exitCode = 3;
  await page.screenshot({ path: outArg, clip: { x: 0, y: 0, width: W, height: H } });
} finally {
  await browser.close();
}
