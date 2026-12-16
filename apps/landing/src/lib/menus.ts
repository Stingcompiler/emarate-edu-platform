import { type NavEntry, type NavLink, isBuilt, shapeNav } from "@ecst/ui/site-nav";

import { menu, pages } from "./api";
import { type Lang, href } from "./i18n";

export type { NavEntry, NavLink };

/** The header or footer as the site shows it: localised, with unbuilt pages removed. The same
 *  rules build the portal's public header (@ecst/ui/site-nav). */
export async function navigation(
  lang: Lang,
  key: "header" | "footer",
  current: string,
): Promise<NavEntry[]> {
  const items = await menu(key);
  const published = new Set((await pages()).map((p) => p.path));
  return shapeNav(items, lang, key, (l, label) => {
    if (l.url.startsWith("https://")) return { label, href: l.url, external: true, active: false };
    const path = l.url.replace(/^\/+|\/+$/g, "");
    if (!isBuilt(path, published)) return null;
    const to = href(lang, path ? `${path}/` : "");
    const active = path ? current.startsWith(to) : current === to;
    return { label, href: to, external: false, active };
  });
}
