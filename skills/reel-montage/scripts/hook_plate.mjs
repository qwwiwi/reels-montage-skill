// Render the static hook (white rounded plates) as a transparent 1080x1920 PNG in headless Chrome.
//
// usage: node hook_plate.mjs <spec.json> <out.png>
//
// spec: {"tool": "Claude и Codex", "lines": ["Лучшие агенты", "[2027]"], "accent": "#E0714F",
//        "top": 300, "toolSize": 112, "claimSize": 100}
// Words in [brackets] are painted in the accent colour (the brackets are dropped). No logos are drawn:
// the tool name is a word (owner review 02.12.2026). puppeteer-core comes from the global HyperFrames
// install, as in measure_boxes.mjs. The page reports the plate boxes on stdout as JSON for the checks.
import { createRequire } from "node:module";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

const [, , specArg, outArg] = process.argv;
if (!specArg || !outArg) {
  console.error("usage: node hook_plate.mjs <spec.json> <out.png>");
  process.exit(2);
}
const spec = JSON.parse(readFileSync(specArg, "utf8"));

const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
// "[word word]" -> accent span; plain spaces stay plain so the spacing before an accent is even
const line = (s) => esc(s).replace(/\[([^\]]+)\]/g, '<span class="a">$1</span>');

const html = `<!doctype html><html><head><meta charset="utf-8"><style>
  html, body { margin:0; width:1080px; height:1920px; background:transparent; }
  body { font-family: "SF Pro Display", system-ui, -apple-system, sans-serif; color:#111111;
         -webkit-font-smoothing: antialiased; }
  .stack { position:absolute; left:0; right:0; top:${spec.top}px; display:flex; flex-direction:column;
           align-items:center; gap:16px; }
  .plate { background:#FFFFFF; border-radius:40px; box-shadow:0 10px 30px rgba(0,0,0,.28);
           text-align:center; font-weight:800; letter-spacing:-0.02em; }
  .tool { font-size:${spec.toolSize}px; line-height:1.08; padding:26px 56px 30px; }
  .claim { font-size:${spec.claimSize}px; line-height:1.08; padding:28px 60px 34px; width:888px; box-sizing:content-box; }
  .a { color:${spec.accent}; }
</style></head><body><div class="stack">
  <div class="plate tool" id="tool">${line(spec.tool)}</div>
  <div class="plate claim" id="claim">${spec.lines.map(line).join("<br>")}</div>
</div></body></html>`;

const globalRoot = execFileSync("npm", ["root", "-g"], { encoding: "utf8" }).trim();
const require = createRequire(resolve(globalRoot, "hyperframes", "package.json"));
const puppeteer = require("puppeteer-core");
const chrome = process.env.CHROME_PATH || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";

const browser = await puppeteer.launch({ executablePath: chrome, headless: true, args: ["--no-sandbox"] });
try {
  const page = await browser.newPage();
  await page.setViewport({ width: 1080, height: 1920, deviceScaleFactor: 1 });
  await page.setContent(html, { waitUntil: "load" });
  await page.evaluate(async () => { await document.fonts.ready; });
  // shrink the tool plate text if it would not fit 1000 px (wide names)
  await page.evaluate(() => {
    const el = document.getElementById("tool");
    let size = parseFloat(getComputedStyle(el).fontSize);
    while (el.getBoundingClientRect().width > 1000 && size > 60) {
      size -= 2;
      el.style.fontSize = `${size}px`;
    }
  });
  const boxes = await page.evaluate(() => {
    const box = (id) => {
      const r = document.getElementById(id).getBoundingClientRect();
      return { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height) };
    };
    const claim = document.getElementById("claim");
    const lineHeights = new Set();
    // every rendered text line of the claim must be one of the spec lines (no wrap inside a line)
    const range = document.createRange();
    range.selectNodeContents(claim);
    for (const r of range.getClientRects()) lineHeights.add(Math.round(r.top));
    return { tool: box("tool"), claim: box("claim"), claimLines: lineHeights.size,
             toolFont: getComputedStyle(document.getElementById("tool")).fontSize,
             family: getComputedStyle(document.body).fontFamily };
  });
  await page.screenshot({ path: outArg, omitBackground: true, clip: { x: 0, y: 0, width: 1080, height: 1920 } });
  console.log(JSON.stringify(boxes));
} finally {
  await browser.close();
}
