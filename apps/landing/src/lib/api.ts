/**
 * Build-time reads of /api/public/* (docs/02 §6). If the API is unreachable
 * (e.g. CI without a backend) pages build with empty sections instead of
 * failing. Production builds set LANDING_STRICT=1 so an API outage fails the
 * deploy instead of publishing an empty site. A 404 is never an error.
 */
import { hideSample, sampleHidden } from "./sample.mjs";

const STRICT = import.meta.env.LANDING_STRICT === "1";
// Build-time only (never shipped to the browser): lets the build skip the API's read throttle.
const BUILD_HEADERS: Record<string, string> = import.meta.env.SITE_BUILD_TOKEN
  ? { "X-Site-Build": import.meta.env.SITE_BUILD_TOKEN }
  : {};
export const API = (import.meta.env.PUBLIC_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");
export const PORTAL = (import.meta.env.PUBLIC_PORTAL_URL ?? "http://localhost:5173").replace(
  /\/$/,
  "",
);

const cache = new Map<string, Promise<unknown>>();
const HIDE_SAMPLE = sampleHidden(import.meta.env);

// A build reads dozens of pages at once; the dev API (runserver) drops connections when
// flooded, so at most a few requests run together and a transient failure is retried.
const MAX_PARALLEL = 6;
let running = 0;
const waiting: (() => void)[] = [];
async function limited<T>(task: () => Promise<T>): Promise<T> {
  if (running >= MAX_PARALLEL) await new Promise<void>((go) => waiting.push(go));
  running++;
  try {
    return await task();
  } finally {
    running--;
    waiting.shift()?.();
  }
}

class Transient extends Error {}
async function fetchJson(path: string, attempts = 3): Promise<unknown> {
  for (let attempt = 1; ; attempt++) {
    try {
      const r = await limited(() =>
        fetch(`${API}/api/public/${path}`, {
          headers: { "Accept-Language": "ar", ...BUILD_HEADERS },
        }),
      );
      if (r.ok) return await r.json();
      if (r.status === 404) return null;
      throw r.status === 429 || r.status >= 500
        ? new Transient(`HTTP ${r.status}`)
        : new Error(`HTTP ${r.status}`);
    } catch (error) {
      const transient = error instanceof Transient || error instanceof TypeError; // network
      if (!transient || attempt >= attempts) throw error;
      await new Promise((wait) => setTimeout(wait, 300 * attempt));
    }
  }
}

export function get<T>(path: string, fallback: T): Promise<T> {
  // A build reads each path once. `astro dev` keeps running, so it reads again: what the portal
  // just published shows on the next load, as production shows it after its rebuild (review
  // 2026-11-10 §3: an event published in the portal never reached the dev site).
  if (import.meta.env.DEV) cache.delete(path);
  if (!cache.has(path)) {
    cache.set(
      path,
      fetchJson(path).catch((error) => {
        if (STRICT) throw new Error(`[landing] /api/public/${path} failed: ${error}`);
        console.warn(`[landing] /api/public/${path} unavailable (${error}); building without it`);
        cache.delete(path); // `astro dev` keeps running: try again on the next request
        return null;
      }),
    );
  }
  return cache.get(path)!.then((data) => {
    const shown = HIDE_SAMPLE && data != null ? hideSample(data) : data;
    return (shown ?? fallback) as T;
  });
}

export type Site = {
  name_ar: string;
  name_en: string;
  tagline: string;
  email: string;
  phone: string;
  whatsapp_e164: string;
  address: string;
  social: Record<string, string>;
  seo: { description?: string };
  // Trust signals the college sets (review 2026-09-30); all optional — nothing shows unset.
  founded_year?: number | null;
  licence_ar?: string;
  licence_en?: string;
  licence_url?: string;
  figures?: { value: string; label_ar: string; label_en?: string }[];
  office_hours_ar?: string;
  office_hours_en?: string;
  /** The home page's headline, one line per line; blank shows the built-in promise. */
  hero_title_ar?: string;
  hero_title_en?: string;
  map_url?: string;
  staff_intro_ar?: string;
  staff_intro_en?: string;
  hero_image_url?: string | null;
  hero_image_alt_ar?: string;
  share_image_url?: string | null;
  /** The college's logo from the site settings; the built-in mark when unset. */
  logo_url?: string | null;
};
export type Intake = {
  id: number;
  accepting: boolean;
  cycle: string;
  opens_at: string;
  closes_at: string;
  seats_left: number | null;
};
/** An open intake as the application wizard sees it (documents per programme). */
export type PublicIntake = {
  id: number;
  program_code: string;
  program_name: string;
  required_documents: { key: string; label: string; required: boolean }[];
};
export type Program = {
  code: string;
  name_ar: string;
  name_en: string;
  degree: string;
  degree_label: string;
  department_code: string;
  department_name: string;
  department_name_en: string;
  duration_terms: number;
  levels_count: number;
  /** The college's stated total to graduate; null until it is entered (never a course sum). */
  credit_hours: number | null;
  /** Yearly fees the college states; null (or missing from an older API) → not shown. */
  fee_sdg?: number | null;
  fee_usd?: number | null;
  intake: Intake | null;
};
export type ProgramDetail = Program & {
  /** Who leads the programme — its own head, or its department's — with their consent
   * (owner, 2026-11-13); absent from an older API. */
  head?: {
    name_ar: string;
    name_en: string;
    title_ar: string;
    title_en: string;
    role: "program_manager" | "department_manager";
  } | null;
  description_ar: string;
  description_en: string;
  /** One item each; empty until the college writes them. */
  outcomes_ar?: string[];
  outcomes_en?: string[];
  careers_ar?: string[];
  careers_en?: string[];
  requirements_ar: string;
  required_documents: { key: string; label: string; required: boolean }[];
  plan: {
    level: number;
    courses: {
      code: string;
      name_ar: string;
      name_en: string;
      credit_hours: number;
      /** The semester of the level, 1 or 2 (owner, 2026-11-05). */
      semester?: number;
      /** The tracks it is for, by id; empty (or an older API) → every student. */
      tracks?: number[];
    }[];
  }[];
  /** The programme branches from this semester of the plan into these (owner, 2026-12-23). */
  tracks_from_semester?: number | null;
  tracks?: { id: number; name_ar: string; name_en: string }[];
};
export type Department = {
  id: number;
  code: string;
  name_ar: string;
  name_en: string;
  description: string;
  manager: string | null;
  teachers: number;
  students: number;
  programs: Program[];
  /** Members who chose to appear, the head first (missing from an older API → none). */
  faculty?: {
    /** The member's page, /staff/<id>/ (owner, 2026-10-30). */
    id?: string;
    name_ar: string;
    name_en: string;
    title_ar: string;
    title_en: string;
    role: "manager" | "teacher" | "ta";
    /** Shown only with the member's consent (owner, 2026-10-30); absent from older APIs. */
    photo?: string | null;
    research_interests?: string;
    qualifications?: {
      degree: string;
      degree_ar: string;
      field: string;
      institution: string;
      year: number | null;
    }[];
    /** Accounts elsewhere the member chose to show (owner, 2026-10-31). */
    links?: { label: string; url: string }[];
  }[];
  /** The department's own public news, newest first. */
  news?: { public_id: string; title: string; body: string; publish_at: string | null }[];
};
export type News = {
  slug: string;
  title: string;
  summary: string;
  body: string;
  cover_url: string | null;
  publish_at: string | null;
  created_at?: string;
};
export type Event = {
  slug: string;
  title: string;
  description: string;
  starts_at: string;
  ends_at: string;
  location: string;
  cover_url?: string | null;
  registration_url: string;
};
export type Announcement = {
  public_id: string;
  title: string;
  body: string;
  publish_at: string | null;
  is_featured: boolean;
  is_pinned?: boolean;
};
export type Block = {
  type: "heading" | "paragraph" | "note" | "html" | "image" | "cta" | "list";
  text?: string;
  html?: string;
  url?: string;
  alt?: string;
  items?: string[];
};
export type Page = {
  slug: string;
  title_ar: string;
  title_en: string;
  blocks: Block[];
  /** How consecutive images show: one per row, or a grid (chosen in the page editor). */
  image_layout?: "single" | "grid";
  seo: { description?: string };
  updated_at: string;
};
/** A page's own description for search results and share cards: its SEO text, else its
 *  first paragraph (≤ 160 characters). */
export function describe(page: Page): string | undefined {
  if (page.seo?.description) return page.seo.description;
  const text = page.blocks.find((b) => b.type === "paragraph" && b.text?.trim())?.text?.trim();
  if (!text) return undefined;
  return text.length > 160 ? `${text.slice(0, 157).trimEnd()}…` : text;
}
export type Stats = { students: number; teachers: number; programs: number; departments: number };

export const site = () =>
  get<Site>("site", {
    name_ar: "كلية الإمارات للعلوم والتكنولوجيا",
    name_en: "Emirates College of Science and Technology",
    tagline: "",
    email: "",
    phone: "",
    whatsapp_e164: "",
    address: "",
    social: {},
    seo: {},
  });
export const programs = () => get<Program[]>("programs", []);
export const intakes = () => get<PublicIntake[]>("intakes", []);
/** The head's name comes from their card in the faculty, which went through the same filters
 * (consent, and a sample hidden in production): the API's `manager` never names a head the
 * page leaves out (review 2026-11-12 — the demo head showed in the header, not among the staff). */
export const departments = () =>
  get<Department[]>("departments", []).then((all) =>
    all.map((d) =>
      d.faculty
        ? { ...d, manager: d.faculty.find((m) => m.role === "manager")?.name_ar ?? null }
        : d,
    ),
  );

export type FacultyMember = NonNullable<Department["faculty"]>[number];
/** A staff member as the site shows them: their departments gathered (one may teach in two). */
export type StaffMember = FacultyMember & {
  id: string;
  departments: { code: string; name_ar: string; name_en: string }[];
};
const ROLE_ORDER = { manager: 0, teacher: 1, ta: 2 } as const;

/** Every member who chose to appear, once each, heads first, then by name (owner, 2026-10-30). */
export async function staff(): Promise<StaffMember[]> {
  const byId = new Map<string, StaffMember>();
  for (const d of await departments()) {
    for (const m of d.faculty ?? []) {
      if (!m.id) continue;
      const where = { code: d.code, name_ar: d.name_ar, name_en: d.name_en };
      const found = byId.get(m.id);
      if (found) {
        found.departments.push(where);
        if (ROLE_ORDER[m.role] < ROLE_ORDER[found.role]) found.role = m.role;
      } else byId.set(m.id, { ...m, id: m.id, departments: [where] });
    }
  }
  return [...byId.values()].sort(
    (a, b) => ROLE_ORDER[a.role] - ROLE_ORDER[b.role] || a.name_ar.localeCompare(b.name_ar, "ar"),
  );
}
/** «الكوادر» in groups (owner, 2026-11-09): «هيئة الإدارة», «هيئة التدريس» and any the site team
 * adds, in their order. A member with an ``id`` has an account; it has a page when it teaches. */
export type StaffGroupMember = {
  id: string | null;
  name_ar: string;
  name_en: string;
  title_ar: string;
  title_en: string;
  position_ar: string;
  position_en: string;
  photo: string | null;
};
export type StaffGroup = {
  id: number;
  name_ar: string;
  name_en: string;
  members: StaffGroupMember[];
};
export const staffGroups = () => get<StaffGroup[]>("staff", []);
export const news = () => get<News[]>("news", []);
export const events = () => get<Event[]>("events", []);
/** Ended events, newest first: their pages stay online (docs/07 §1). */
export const pastEvents = () => get<Event[]>("events?past=1", []);
export const announcements = () => get<Announcement[]>("announcements", []);
export type Regulation = {
  public_id: string;
  title: string;
  body: string;
  category: string;
  category_label: string;
  version: string;
  effective_from: string | null;
  published_at: string | null;
  has_file: boolean;
};
export const regulations = () => get<Regulation[]>("regulations", []);
export type Calendar = {
  terms: {
    name_ar: string;
    name_en: string;
    starts_on: string;
    ends_on: string;
    is_current: boolean;
  }[];
  admission: { name: string; opens_at: string; closes_at: string } | null;
};
export const calendar = () => get<Calendar>("calendar", { terms: [], admission: null });
/** Published CMS pages. `path` is where the site serves each one: the college's official
 *  pages at their own path (about/dean, privacy …), any other page under p/. */
export type PageRef = {
  slug: string;
  path: string;
  title_ar: string;
  title_en: string;
  updated_at: string;
};
/** Pages whose text shows inside another page and that have no address of their own: the
 *  admissions questions (on the admissions page). Menus, the sitemap and the lists never link
 *  them (a link would be a 404). */
const INSIDE_ANOTHER = new Set(["admissions/faq"]);
export const pages = async () => {
  const refs = (await get<PageRef[]>("pages", [])).filter((ref) => !INSIDE_ANOTHER.has(ref.path));
  if (!HIDE_SAMPLE) return refs;
  // A page made only of sample content is hidden (see lib/sample.mjs): drop it from the list too,
  // so menus, the sitemap and the about page never link to it.
  const shown = await Promise.all(refs.map(async (ref) => ((await page(ref.slug)) ? ref : null)));
  return shown.filter((ref): ref is PageRef => ref !== null);
};
/** One published page by slug (official slugs keep their "/"). */
export const page = (slug: string) =>
  get<Page | null>(`pages/${slug.split("/").map(encodeURIComponent).join("/")}`, null);
export const stats = () =>
  get<Stats>("stats", { students: 0, teachers: 0, programs: 0, departments: 0 });
export type MenuLink = { id: number; label_ar: string; label_en: string; url: string };
export type MenuItem = MenuLink & { order: number; children: MenuLink[] };
/** The header and footer the site manager edits (portal → محتوى الموقع → القوائم). */
export const menu = (key: "header" | "footer") =>
  get<{ key: string; items: MenuItem[] } | null>(`menus/${key}`, null).then((m) => m?.items ?? []);
