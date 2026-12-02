import { readFile } from "node:fs/promises";
import path from "node:path";

import type { APIRoute } from "astro";
import sharp from "sharp";

import { API, PORTAL, site } from "../lib/api";

const SIZE = 192; // a multiple of 48, as search engines ask of a site icon

/**
 * The tab and home-screen icon, served from the site's own address: the logo the owner chose
 * in the site settings (it lives on the portal's domain and may be a JPEG of any shape), cut
 * to a square PNG; the built-in mark when there is no logo or it cannot be fetched.
 */
export const GET: APIRoute = async () => {
  const s = await site();
  let source: Uint8Array | undefined;
  // The API's cut of the logo (round, no paper around it — owner, 2026-12-02), else the upload.
  for (const url of s.logo_url ? [`${API}/api/public/portal-icon/192.png`, s.logo_url] : []) {
    try {
      const response = await fetch(new URL(url, PORTAL));
      if (response.ok) {
        source = new Uint8Array(await response.arrayBuffer());
        break;
      }
    } catch {
      /* the next one, or the built-in mark below */
    }
  }
  source ??= await readFile(path.resolve("public/favicon.svg"));
  const png = await sharp(source)
    .resize(SIZE, SIZE, { fit: "contain", background: { r: 0, g: 0, b: 0, alpha: 0 } })
    .png({ palette: true, quality: 80, compressionLevel: 9 })
    .toBuffer();
  return new Response(new Uint8Array(png), { headers: { "Content-Type": "image/png" } });
};
