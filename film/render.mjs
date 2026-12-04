// Renders the film to an MP4: every frame is asked for by its second and drawn by Chromium,
// then piped to ffmpeg. `node film/render.mjs [--chapters student,credit] [--frames 3,12.5]
// [--out file.mp4] [--fps 30] [--vertical 1]`. With --frames it writes those seconds as PNG
// stills instead; --vertical renders the 1080×1920 cut.
import { spawn } from "node:child_process";
import { createReadStream, existsSync, mkdirSync, statSync } from "node:fs";
import { createServer } from "node:http";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const require = createRequire(path.join(root, "e2e/"));
const { chromium } = require("@playwright/test");

const args = Object.fromEntries(
  process.argv
    .slice(2)
    .flatMap((arg, i, all) => (arg.startsWith("--") ? [[arg.slice(2), all[i + 1]]] : [])),
);
const fps = Number(args.fps ?? 30);
const outDir = path.join(root, "Claude outputs/launch-film");
const out = path.resolve(args.out ?? path.join(outDir, "film.mp4"));
mkdirSync(path.dirname(out), { recursive: true });

// The page loads modules, fonts and stills by relative path: a file server for this run only.
const TYPES = {
  ".html": "text/html",
  ".js": "text/javascript",
  ".css": "text/css",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".woff2": "font/woff2",
  ".woff": "font/woff",
};
const server = createServer((request, response) => {
  const file = path.join(root, decodeURIComponent(new URL(request.url, "http://x").pathname));
  if (!file.startsWith(root) || !existsSync(file) || !statSync(file).isFile()) {
    response.writeHead(404).end();
    return;
  }
  response.writeHead(200, {
    "content-type": TYPES[path.extname(file)] ?? "application/octet-stream",
  });
  createReadStream(file).pipe(response);
});
await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
const base = `http://127.0.0.1:${server.address().port}/film/index.html?render${args.chapters ? `&chapters=${args.chapters}` : ""}${args.vertical ? "&vertical" : ""}`;

const browser = await chromium.launch();
const page = await browser.newPage({
  viewport: args.vertical ? { width: 1080, height: 1920 } : { width: 1920, height: 1080 },
  deviceScaleFactor: 1,
});
page.on("pageerror", (error) => console.error("page error:", error.message));
page.on("requestfailed", (request) => console.error("missing:", request.url()));
await page.goto(base);
await page.evaluate(() => window.film.ready);
const duration = await page.evaluate(() => window.film.duration);

if (args.frames) {
  for (const second of args.frames.split(",").map(Number)) {
    await page.evaluate((t) => window.film.seek(t), second);
    const file = path.join(
      path.dirname(out),
      `frame-${args.vertical ? "v-" : ""}${second.toFixed(1)}.png`,
    );
    await page.screenshot({ path: file });
    console.log(file);
  }
} else {
  const total = Math.round(duration * fps);
  const ffmpeg = spawn(
    "ffmpeg",
    [
      "-y",
      "-loglevel",
      "error",
      "-f",
      "image2pipe",
      "-framerate",
      String(fps),
      "-c:v",
      "mjpeg",
      "-i",
      "-",
      // JPEG frames are full-range; players (and WhatsApp) expect limited range in an MP4.
      "-vf",
      "scale=in_range=full:in_color_matrix=bt601:out_range=tv:out_color_matrix=bt709,format=yuv420p",
      "-color_range",
      "tv",
      "-colorspace",
      "bt709",
      "-color_primaries",
      "bt709",
      "-color_trc",
      "bt709",
      "-c:v",
      "libx264",
      "-preset",
      "slow",
      "-crf",
      "17",
      "-movflags",
      "+faststart",
      out,
    ],
    { stdio: ["pipe", "inherit", "inherit"] },
  );
  for (let frame = 0; frame < total; frame++) {
    await page.evaluate((t) => window.film.seek(t), frame / fps);
    const image = await page.screenshot({ type: "jpeg", quality: 95 });
    if (!ffmpeg.stdin.write(image))
      await new Promise((resolve) => ffmpeg.stdin.once("drain", resolve));
    if (frame % 150 === 0) console.log(`${frame}/${total}`);
  }
  ffmpeg.stdin.end();
  await new Promise((resolve) => ffmpeg.on("close", resolve));
  console.log(`${out} (${duration.toFixed(1)} s)`);
}
await browser.close();
server.close();
