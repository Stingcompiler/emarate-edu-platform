import type { Lang } from "./i18n";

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

/** The icon and hint of a menu link, from its address ("/ar/programs/" → programs). */
export function hintFor(
  lang: Lang,
  href: string,
  external: boolean,
): { icon: Icon; hint?: string } {
  if (external) return { icon: "external" };
  const path = href.replace(/^\/(ar|en)\/?/, "").replace(/\/+$/, "");
  const section = path.split("/")[0] ?? "";
  const icon: Icon = section in ICONS && section !== "page" ? (section as Icon) : "page";
  // A sub-page («about/dean») shares its section's icon, not its description.
  const text = path === section ? HINTS[section] : undefined;
  return { icon, hint: text ? (lang === "ar" ? text[0] : text[1]) : undefined };
}
