/**
 * The public header's menu, shared by the site (apps/landing: SiteHeader.astro, lib/menus.ts)
 * and the portal's public pages (apps/portal: components/VisitorNav.tsx), so the two headers
 * show the same sections, groups, icons and hints (owner, 2026-12-16: «all the landing page
 * navbar must be the same»).
 */
export type Lang = "ar" | "en";

export type MenuLink = { id: number; label_ar: string; label_en: string; url: string };
export type MenuItem = MenuLink & { order: number; children: MenuLink[] };
export type NavLink = { label: string; href: string; external: boolean; active: boolean };
export type NavEntry = NavLink & { children: NavLink[] };

/** Sections the site builds; links to anything else are hidden, never a 404. */
export const SECTIONS = new Set([
  "",
  "about",
  "departments",
  "programs",
  "admissions",
  "news",
  "events",
  "announcements",
  "calendar",
  "regulations",
  "contact",
]);
/** Sections whose sub-pages come from the data (a programme, a news item …). */
export const COLLECTIONS = ["departments/", "programs/", "news/", "events/", "announcements/"];

/** Is this site path built: a section, a published page, or an item of a collection. */
export function isBuilt(path: string, published: Set<string>): boolean {
  return SECTIONS.has(path) || published.has(path) || COLLECTIONS.some((c) => path.startsWith(c));
}

/** The code's own navigation: used until the menus are saved, or when the API is down. */
export const FALLBACK_MENU: MenuItem[] = (
  [
    ["عن الكلية", "About", "/about"],
    ["الأقسام", "Departments", "/departments"],
    ["البرامج", "Programmes", "/programs"],
    ["القبول", "Admission", "/admissions"],
    ["الأخبار والفعاليات", "News & events", "/news"],
    ["تواصل", "Contact", "/contact"],
  ] as const
).map(([label_ar, label_en, url], i) => ({
  id: -i,
  label_ar,
  label_en,
  url,
  order: i,
  children: [],
}));

const pick = (lang: Lang, ar: string, en: string) => (lang === "en" && en ? en : ar);

/**
 * The menu as the header shows it: localised, unbuilt pages removed, a group whose links are
 * all unpublished left out, a one-link group shown as that link. `link` turns one saved link
 * into the header's (its address and whether it is the current page), or null when unbuilt.
 */
export function shapeNav(
  items: MenuItem[],
  lang: Lang,
  key: "header" | "footer",
  link: (l: MenuLink, label: string) => NavLink | null,
): NavEntry[] {
  const out: NavEntry[] = [];
  const one = (l: MenuLink) => link(l, pick(lang, l.label_ar, l.label_en));
  for (const item of items.length ? items : FALLBACK_MENU) {
    const label = pick(lang, item.label_ar, item.label_en);
    const children = item.children.map(one).filter((l): l is NavLink => l !== null);
    if (item.children.length) {
      if (!children.length) continue; // nothing in the group is published yet
      if (children.length === 1 && key === "header") {
        // A one-link group is just a link, not a dropdown.
        out.push({ ...children[0]!, label, children: [] });
        continue;
      }
      out.push({
        label,
        href: "",
        external: false,
        active: children.some((c) => c.active),
        children,
      });
    } else {
      const self = one(item);
      if (self) out.push({ ...self, children: [] });
    }
  }
  return out;
}

/** Lucide-style strokes (24×24) for the menu's sections; one icon per kind of page. */
export const ICONS = {
  about: ["M3 22h18", "M6 18v-7", "M10 18v-7", "M14 18v-7", "M18 18v-7", "M12 2 20 7H4Z"],
  departments: ["m12 2 9 5-9 5-9-5Z", "m3 12 9 5 9-5", "m3 17 9 5 9-5"],
  programs: ["M22 10 12 5 2 10l10 5Z", "M6 12v5c3 3 9 3 12 0v-5"],
  admissions: [
    "M9 2h6v4H9Z",
    "M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2",
    "m9 14 2 2 4-4",
  ],
  calendar: [
    "M8 2v4",
    "M16 2v4",
    "M3 10h18",
    "M5 4h14a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Z",
  ],
  regulations: [
    "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z",
    "M14 2v6h6",
    "M8 13h8",
    "M8 17h5",
  ],
  news: [
    "M4 22h16a2 2 0 0 0 2-2V4a2 2 0 0 0-2-2H8a2 2 0 0 0-2 2v16a2 2 0 0 1-2 2Zm0 0a2 2 0 0 1-2-2v-9c0-1.1.9-2 2-2h2",
    "M18 14h-8",
    "M15 18h-5",
    "M10 6h8v4h-8Z",
  ],
  announcements: ["m3 11 18-5v12L3 14Z", "M11.6 16.8a3 3 0 1 1-5.8-1.6"],
  events: [
    "M2 9a3 3 0 0 1 0 6v2a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-2a3 3 0 0 1 0-6V7a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2Z",
    "M13 5v2",
    "M13 17v2",
    "M13 11v2",
  ],
  contact: ["M7.9 20A9 9 0 1 0 4 16.1L2 22Z"],
  page: ["M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z", "M14 2v6h6"],
  external: ["M7 17 17 7", "M7 7h10v10"],
} as const;
export type Icon = keyof typeof ICONS;

/** The three display modes, with the strokes of their icons (the header's theme menu). */
export const THEME_ICONS = {
  light: [
    "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8Z",
    "M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41",
  ],
  warm: [
    "M12 10V2M4.93 10.93l1.41 1.41M2 18h2M20 18h2M19.07 10.93l-1.41 1.41M22 22H2M8 6l4-4 4 4M16 18a4 4 0 0 0-8 0",
  ],
  dark: ["M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"],
} as const;

/** One line under a section's name in the menu panels: what the visitor finds there. Only for
 *  the site's own sections (their content is known); any other link shows its name alone. */
const HINTS: Record<string, [ar: string, en: string]> = {
  about: ["تعرّف على الكلية", "Get to know the college"],
  departments: ["أقسام الكلية العلمية", "The college's academic departments"],
  programs: ["برامج البكالوريوس والدبلوم", "Bachelor's and diploma programmes"],
  admissions: ["كيف ومتى تقدّم", "How and when to apply"],
  calendar: ["مواعيد العام الدراسي", "Dates of the academic year"],
  regulations: ["لوائح الكلية وأنظمتها", "The college's rules and regulations"],
  news: ["آخر ما جرى في الكلية", "The latest from the college"],
  announcements: ["إعلانات الكلية الرسمية", "The college's official notices"],
  events: ["الفعاليات القادمة والسابقة", "Upcoming and past events"],
  contact: ["طرق التواصل ونموذج المراسلة", "Ways to reach us and a message form"],
};

/** The icon and hint of a menu link, from its address ("/ar/programs/" or a full URL of the
 *  site → programs). */
export function hintFor(
  lang: Lang,
  href: string,
  external: boolean,
): { icon: Icon; hint?: string } {
  if (external) return { icon: "external" };
  const path = href
    .replace(/^https?:\/\/[^/]+/, "")
    .replace(/^\/(ar|en)\/?/, "")
    .replace(/\/+$/, "");
  const section = path.split("/")[0] ?? "";
  const icon: Icon = section in ICONS && section !== "page" ? (section as Icon) : "page";
  // A sub-page («about/dean») shares its section's icon, not its description.
  const text = path === section ? HINTS[section] : undefined;
  return { icon, hint: text ? (lang === "ar" ? text[0] : text[1]) : undefined };
}
