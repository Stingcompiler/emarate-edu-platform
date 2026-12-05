// Renders the portfolio boards (film/portfolio.js) from the film's stills:
// `node film/portfolio.mjs [--boards 01-cover,02-student]`. Writes each board twice into
// `Claude outputs/portfolio/ecst/`: a 3200×2000 PNG master and a 1600×1000 WebP for the web.
import { mkdirSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { serve } from "./serve.mjs";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const require = createRequire(path.join(root, "e2e/"));
const { chromium } = require("@playwright/test");

const args = Object.fromEntries(
  process.argv
    .slice(2)
    .flatMap((arg, i, all) => (arg.startsWith("--") ? [[arg.slice(2), all[i + 1]]] : [])),
);
const out = path.join(root, "Claude outputs/portfolio/ecst");
mkdirSync(out, { recursive: true });

const server = await serve(root);
const browser = await chromium.launch();
const page = await browser.newPage({
  viewport: { width: 1600, height: 1000 },
  deviceScaleFactor: 2,
});
page.on("pageerror", (error) => console.error("page error:", error.message));
page.on("requestfailed", (request) => console.error("missing:", request.url()));

const open = async (board) => {
  await page.goto(`${server.origin}/film/portfolio.html?board=${board}`);
  await page.evaluate(() => window.portfolio.ready);
};
await open("01-cover");
const boards = args.boards?.split(",") ?? (await page.evaluate(() => window.portfolio.boards));

for (const board of boards) {
  await open(board);
  const png = await page.screenshot({ type: "png" });
  writeFileSync(path.join(out, `${board}.png`), png);
  // Chromium encodes the WebP: no other tool needed.
  const webp = await page.evaluate(async (data) => {
    const image = new Image();
    image.src = `data:image/png;base64,${data}`;
    await image.decode();
    const canvas = document.createElement("canvas");
    canvas.width = 1600;
    canvas.height = 1000;
    const context = canvas.getContext("2d");
    context.imageSmoothingQuality = "high";
    context.drawImage(image, 0, 0, 1600, 1000);
    return canvas.toDataURL("image/webp", 0.9).split(",")[1];
  }, png.toString("base64"));
  writeFileSync(path.join(out, `${board}.webp`), Buffer.from(webp, "base64"));
  console.log(board);
}
await browser.close();
server.close();
