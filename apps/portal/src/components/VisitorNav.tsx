import {
  FALLBACK_MENU,
  type Icon,
  ICONS,
  type MenuItem,
  type NavEntry,
  THEME_ICONS,
  hintFor,
  isBuilt,
  shapeNav,
} from "@ecst/ui/site-nav";
import { useQuery } from "@tanstack/react-query";
import { type CSSProperties, type ReactNode, useEffect, useRef, useState } from "react";
import { Link, useLocation } from "react-router";

import { api } from "../lib/api";
import { isStandalone } from "../lib/push";
import { siteUrl, useSiteLogo } from "../lib/site";
import { type Mode, useTheme } from "../lib/theme";

/**
 * The public site's header, the same on the portal's public pages (sign-in, apply, track…)
 * as on the site itself (owner, 2026-12-16: «all the landing page navbar must be the same").
 * A port of apps/landing/src/components/SiteHeader.astro: the same markup and classes, the
 * same styles (@ecst/ui site-header.css), the same menu (the site manager's header menu,
 * shaped by @ecst/ui/site-nav) and the same behaviour (Base.astro's scripts): hidden while
 * the page scrolls down, a shadow once content passes under it, one menu open at a time,
 * closed by a tap outside or Esc. Keep the two in step.
 */

const SITE_NAME = "كلية الإمارات للعلوم والتكنولوجيا";
const SHORT_NAME = "كلية الإمارات";

const THEMES: { key: Mode; label: string; short: string }[] = [
  { key: "light", label: "الوضع الفاتح", short: "فاتح" },
  { key: "warm", label: "الوضع الدافئ", short: "دافئ" },
  { key: "dark", label: "الوضع الداكن", short: "داكن" },
];

/** A site path as the site writes its links ("programs/it" → "/ar/programs/it/"). */
function sitePath(path: string): string {
  const parts = path.split("/").map((part) => {
    try {
      return encodeURIComponent(decodeURIComponent(part));
    } catch {
      return encodeURIComponent(part);
    }
  });
  return `/ar/${parts.join("/")}/`.replace(/\/\/+/g, "/");
}

/** The header menu the site shows, and whether an intake is open («قدّم الآن» beside sign-in). */
function useSiteHeader(): { header: NavEntry[] | null; applying: boolean } {
  const quiet = { staleTime: 60 * 60_000, retry: false, meta: { silent: true } } as const;
  const menu = useQuery({
    queryKey: ["public", "menus", "header"],
    queryFn: async () =>
      ((await api.GET("/api/public/menus/{key}", { params: { path: { key: "header" } } })).data
        ?.items ?? []) as MenuItem[],
    ...quiet,
  });
  const pages = useQuery({
    queryKey: ["public", "pages"],
    queryFn: async () => (await api.GET("/api/public/pages")).data ?? [],
    ...quiet,
  });
  const programs = useQuery({
    queryKey: ["public", "programs"],
    queryFn: async () => (await api.GET("/api/public/programs")).data ?? [],
    ...quiet,
  });
  const ready = !menu.isPending && !pages.isPending;
  // Published *and* built: a page of sample text or guidance only is not on the site.
  const published = new Set(
    (pages.data ?? []).filter((p) => p.has_content !== false).map((p) => p.path),
  );
  const header = ready
    ? shapeNav(menu.data?.length ? menu.data : FALLBACK_MENU, "ar", "header", (l, label) => {
        if (l.url.startsWith("https://"))
          return { label, href: l.url, external: true, active: false };
        const path = l.url.replace(/^\/+|\/+$/g, "");
        if (!isBuilt(path, published)) return null;
        // The portal is not a page of the site: no section is the current one.
        return {
          label,
          href: siteUrl(path ? sitePath(path) : "/ar/"),
          external: false,
          active: false,
        };
      })
    : null;
  const applying = (programs.data ?? []).some((p) => p.intake?.accepting);
  return { header, applying };
}

const ext = (external: boolean) => (external ? { rel: "noopener", target: "_blank" as const } : {});

function Strokes({
  d,
  size,
  width = 1.75,
  className,
}: {
  d: readonly string[];
  size: number;
  width?: number;
  className?: string;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={width}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={className}
    >
      {d.map((path) => (
        <path key={path} d={path} />
      ))}
    </svg>
  );
}

function SectionIcon({ icon, size }: { icon: Icon; size: number }) {
  return (
    <Strokes
      d={ICONS[icon]}
      size={size}
      className={icon === "external" ? "rtl:-scale-x-100" : undefined}
    />
  );
}

function Globe() {
  return (
    <svg
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      aria-hidden="true"
    >
      <circle cx="12" cy="12" r="10" />
      <path d="M2 12h20M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10Z" />
    </svg>
  );
}

/** A highlight slides to the section under the pointer or the keyboard focus (none under
 *  «reduce motion»: it moves at once). */
function useGlow(nav: React.RefObject<HTMLElement | null>, ready: boolean) {
  useEffect(() => {
    const track = nav.current;
    const glow = track?.querySelector<HTMLElement>("[data-nav-glow]");
    if (!track || !glow) return;
    track.classList.add("js-glow");
    const to = (item: Element | null | undefined) => {
      if (!(item instanceof HTMLElement)) return glow.removeAttribute("data-on");
      const box = item.getBoundingClientRect();
      const left = box.left - track.getBoundingClientRect().left;
      // From nothing it appears in place; from another section it slides.
      const jump = !glow.hasAttribute("data-on");
      if (jump) glow.setAttribute("data-jump", "");
      glow.style.setProperty("--x", `${left}px`);
      glow.style.setProperty("--w", `${box.width}px`);
      glow.setAttribute("data-on", "");
      if (jump) {
        void glow.offsetWidth; // the new place is taken without a transition
        glow.removeAttribute("data-jump");
      }
    };
    const item = (e: Event) => (e.target as Element).closest("[data-nav-item]");
    const over = (e: Event) => to(item(e));
    const leave = () => to(null);
    const focus = (e: Event) => (e.target as Element).matches(":focus-visible") && to(item(e));
    track.addEventListener("pointerover", over);
    track.addEventListener("pointerleave", leave);
    track.addEventListener("focusin", focus);
    track.addEventListener("focusout", leave);
    return () => {
      track.removeEventListener("pointerover", over);
      track.removeEventListener("pointerleave", leave);
      track.removeEventListener("focusin", focus);
      track.removeEventListener("focusout", leave);
    };
  }, [nav, ready]);
}

/** A panel stays on screen: near an edge it moves in rather than spill over it. */
function keepOnScreen(menu: HTMLDetailsElement) {
  const panel = menu.querySelector<HTMLElement>("[data-panel]");
  if (!panel || !menu.open) return;
  panel.style.removeProperty("--shift");
  const box = panel.getBoundingClientRect();
  const room = 12;
  const shift =
    box.left < room
      ? room - box.left
      : box.right > innerWidth - room
        ? innerWidth - room - box.right
        : 0;
  panel.style.setProperty("--shift", `${shift}px`);
}

export function VisitorNav() {
  const { header, applying } = useSiteHeader();
  const logo = useSiteLogo();
  const theme = useTheme();
  const location = useLocation();
  const bar = useRef<HTMLElement>(null);
  const nav = useRef<HTMLElement>(null);
  const [scrolled, setScrolled] = useState(false);
  const [away, setAway] = useState(false);
  useGlow(nav, header !== null);

  const menus = () => [
    ...(bar.current?.querySelectorAll<HTMLDetailsElement>("details[data-menu]") ?? []),
  ];
  const closeAll = () => menus().forEach((d) => (d.open = false));

  // A page change inside the portal closes whatever menu led there.
  useEffect(closeAll, [location.pathname]);

  useEffect(() => {
    // The header floats (a shadow) once content scrolls under it. It gets out of the way while
    // the page scrolls down and comes back as soon as the scrolling stops or turns up; never
    // while one of its menus is open.
    let lastY = window.scrollY;
    let idle: number | undefined;
    const onScroll = () => {
      const y = window.scrollY;
      setScrolled(y > 8);
      const menuOpen = menus().some((d) => d.open);
      if (y < 80 || y < lastY - 4 || menuOpen) setAway(false);
      else if (y > lastY + 4) setAway(true);
      lastY = y;
      window.clearTimeout(idle);
      idle = window.setTimeout(() => setAway(false), 400);
    };
    onScroll();
    // Menus are <details> (they work without JS); this makes them behave like menus: one open
    // at a time, closed by a tap outside or by Esc.
    const outside = (e: MouseEvent) =>
      menus().forEach((d) => d.open && !d.contains(e.target as Node) && (d.open = false));
    const escape = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      menus().forEach((d) => {
        if (!d.open) return;
        d.open = false;
        d.querySelector("summary")?.focus();
      });
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    document.addEventListener("click", outside);
    document.addEventListener("keydown", escape);
    return () => {
      window.removeEventListener("scroll", onScroll);
      document.removeEventListener("click", outside);
      document.removeEventListener("keydown", escape);
      window.clearTimeout(idle);
    };
  }, []);

  const onToggle = (e: React.SyntheticEvent<HTMLDetailsElement>) => {
    const d = e.currentTarget;
    if (d.open) menus().forEach((o) => o !== d && (o.open = false));
    keepOnScreen(d);
  };

  // The installed app is the portal only (owner, 2026-10-30): no site navigation inside it.
  if (isStandalone()) return null;

  // The sheet's rows come in one after another (style --i).
  let row = 0;
  const nextRow = () => ({ "--i": row++ }) as CSSProperties;
  const themeButtons = (render: (m: (typeof THEMES)[number], pressed: boolean) => ReactNode) =>
    THEMES.map((m) => render(m, theme.mode === m.key));
  const setTheme = (key: Mode, button: HTMLElement) => {
    theme.set(key, button);
    button.closest("details")?.removeAttribute("open");
  };

  return (
    <header
      ref={bar}
      data-scrolled={scrolled ? "" : undefined}
      data-away={away ? "" : undefined}
      onFocus={() => setAway(false)}
      className="motion-header site-header sticky top-0 z-30 border-b border-transparent glass-bar data-scrolled:border-border-soft print:hidden"
    >
      <div className="mx-auto flex h-16 max-w-6xl items-center gap-2 px-4 sm:gap-3 lg:grid lg:grid-cols-[minmax(0,1fr)_auto_minmax(max-content,1fr)] lg:gap-6 lg:px-8">
        {/* Visitors came from the college's site: its name takes them back. */}
        <a
          href={siteUrl("/ar/")}
          className="flex min-h-11 min-w-0 items-center gap-2.5 text-sm font-bold text-text lg:justify-self-start"
        >
          <img
            src={logo}
            alt=""
            width={36}
            height={36}
            className="size-9 rounded-full object-contain"
          />
          <span className="truncate sm:hidden lg:inline xl:hidden">{SHORT_NAME}</span>
          <span className="hidden truncate sm:inline lg:hidden xl:inline">{SITE_NAME}</span>
        </a>

        <nav
          ref={nav}
          data-nav
          className="nav-track seg-track relative hidden min-h-11 items-center gap-0.5 rounded-[calc(var(--radius-md)+4px)] bg-surface-alt p-1 lg:flex"
          aria-label="الرئيسية"
        >
          <span data-nav-glow className="nav-glow" aria-hidden="true" />
          {header?.map((e) =>
            e.children.length ? (
              <details key={e.label} data-menu className="relative" onToggle={onToggle}>
                <summary
                  data-nav-item
                  className="nav-item flex h-9 cursor-pointer list-none items-center gap-1 rounded-md px-3 text-sm font-semibold whitespace-nowrap"
                >
                  {e.label}
                  <Strokes
                    d={["m6 9 6 6 6-6"]}
                    size={12}
                    width={2.5}
                    className="motion-chevron opacity-60"
                  />
                </summary>
                <div
                  data-panel
                  className={`nav-panel motion-drop absolute start-0 top-full z-30 mt-3 grid gap-0.5 rounded-lg border border-border-soft bg-surface p-2 shadow-lg ${
                    e.children.length > 3 ? "w-[34rem] grid-cols-2" : "w-80"
                  }`}
                >
                  {e.children.map((c) => {
                    const { icon, hint } = hintFor("ar", c.href, c.external);
                    return (
                      <a
                        key={c.href}
                        href={c.href}
                        {...ext(c.external)}
                        className="group/item flex items-start gap-3 rounded-md p-2.5 hover:bg-surface-alt focus-visible:bg-surface-alt"
                      >
                        <span className="grid size-9 shrink-0 place-items-center rounded-md bg-surface-alt text-primary">
                          <SectionIcon icon={icon} size={18} />
                        </span>
                        <span className="min-w-0 pt-0.5">
                          <span className="block text-sm font-semibold text-text">{c.label}</span>
                          {hint && (
                            <span className="mt-0.5 block text-xs leading-5 text-text-muted">
                              {hint}
                            </span>
                          )}
                        </span>
                      </a>
                    );
                  })}
                </div>
              </details>
            ) : (
              <a
                key={e.href}
                data-nav-item
                href={e.href}
                {...ext(e.external)}
                className="nav-item flex h-9 items-center rounded-md px-3 text-sm font-semibold whitespace-nowrap"
              >
                {e.label}
              </a>
            ),
          )}
        </nav>

        <div className="ms-auto flex items-center gap-1 sm:gap-1.5 lg:ms-0 lg:justify-self-end">
          {/* The theme button opens the three modes to choose from (owner, 2026-10-30). */}
          <details data-menu className="relative hidden sm:block" onToggle={onToggle}>
            <summary
              className="grid size-10 cursor-pointer list-none place-items-center rounded-md text-text-muted hover:bg-surface-alt hover:text-text"
              aria-label="المظهر"
            >
              <Strokes d={THEME_ICONS[theme.mode]} size={20} />
            </summary>
            <div className="motion-drop absolute end-0 top-full z-30 mt-3 w-48 rounded-lg border border-border-soft bg-surface p-1.5 shadow-lg">
              {themeButtons((m, pressed) => (
                <button
                  key={m.key}
                  type="button"
                  aria-pressed={pressed}
                  onClick={(e) => setTheme(m.key, e.currentTarget)}
                  className="flex min-h-11 w-full items-center gap-3 rounded-md px-3 text-sm text-text hover:bg-surface-alt aria-pressed:bg-primary-soft aria-pressed:font-bold aria-pressed:text-primary-700"
                >
                  <Strokes d={THEME_ICONS[m.key]} size={18} />
                  {m.label}
                </button>
              ))}
            </div>
          </details>
          {/* The other language: the English site (the portal itself is in Arabic). */}
          <a
            href={siteUrl("/en/")}
            hrefLang="en"
            lang="en"
            aria-label="English"
            className="hidden h-10 items-center gap-1.5 rounded-md px-2.5 text-xs font-bold text-text-muted hover:bg-surface-alt hover:text-text sm:inline-flex"
          >
            <Globe />
            EN
          </a>
          <Link
            to="/login"
            className={`inline-flex min-h-11 items-center whitespace-nowrap rounded-md px-3 text-xs font-semibold text-text hover:bg-surface-alt sm:text-sm ${
              applying ? "" : "bg-surface-alt"
            }`}
          >
            {applying ? (
              <>
                <span className="sm:hidden">البوابة</span>
                <span className="hidden sm:inline">دخول المنصة</span>
              </>
            ) : (
              "دخول المنصة"
            )}
          </Link>
          {applying && (
            <Link
              to="/apply"
              className="group/apply inline-flex min-h-11 items-center gap-1.5 whitespace-nowrap rounded-md bg-accent px-3.5 text-xs font-bold text-on-primary shadow-sm hover:bg-accent-hover sm:text-sm"
            >
              قدّم الآن
              <Strokes
                d={["M19 12H5M12 19l-7-7 7-7"]}
                size={16}
                width={2.25}
                className="hidden transition-transform group-hover/apply:-translate-x-0.5 sm:block"
              />
            </Link>
          )}

          <details data-menu data-sheet className="lg:hidden" onToggle={onToggle}>
            <summary
              className="grid size-11 cursor-pointer list-none place-items-center rounded-md hover:bg-surface-alt"
              aria-label="القائمة"
            >
              <svg
                className="motion-burger"
                width="20"
                height="20"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                aria-hidden="true"
              >
                <path d="M4 7h16" />
                <path d="M4 12h16" />
                <path d="M4 17h16" />
              </svg>
            </summary>
            {/* h-[…] not bottom-0: the header's glass (backdrop-filter) is the containing block
                of anything fixed inside it, so «bottom» would be the header's own bottom edge. */}
            <div className="site-sheet motion-drop fixed inset-x-0 top-16 flex h-[calc(100dvh-4rem)] flex-col border-t border-border-soft bg-surface">
              <div className="flex-1 overflow-y-auto overscroll-contain px-4 pt-1 pb-6">
                <div className="mx-auto max-w-2xl">
                  {header?.map((e) =>
                    e.children.length ? (
                      // Groups are folded on phones: every group title shows at once.
                      <details
                        key={e.label}
                        className="sheet-row group border-b border-border-soft"
                        style={nextRow()}
                      >
                        <summary className="flex min-h-14 cursor-pointer list-none items-center justify-between gap-3 text-lg font-bold text-text">
                          {e.label}
                          <span className="grid size-8 place-items-center rounded-full bg-surface-alt text-text-muted transition-transform group-open:rotate-180">
                            <Strokes d={["m6 9 6 6 6-6"]} size={16} width={2} />
                          </span>
                        </summary>
                        <div className="grid gap-1 pb-3 sm:grid-cols-2">
                          {e.children.map((c) => (
                            <a
                              key={c.href}
                              href={c.href}
                              {...ext(c.external)}
                              className="flex min-h-12 items-center gap-3 rounded-md px-2 text-[15px] font-semibold text-text hover:bg-surface-alt"
                            >
                              <span className="grid size-8 shrink-0 place-items-center rounded-md bg-surface-alt text-primary">
                                <SectionIcon
                                  icon={hintFor("ar", c.href, c.external).icon}
                                  size={16}
                                />
                              </span>
                              {c.label}
                            </a>
                          ))}
                        </div>
                      </details>
                    ) : (
                      <a
                        key={e.href}
                        href={e.href}
                        {...ext(e.external)}
                        style={nextRow()}
                        className="sheet-row flex min-h-14 items-center justify-between gap-3 border-b border-border-soft text-lg font-bold text-text"
                      >
                        {e.label}
                        <Strokes
                          d={["m15 18-6-6 6-6"]}
                          size={18}
                          width={2}
                          className="text-text-muted"
                        />
                      </a>
                    ),
                  )}
                  <div
                    className="sheet-row flex flex-wrap items-center gap-2 pt-5"
                    style={nextRow()}
                  >
                    <a
                      href={siteUrl("/en/")}
                      hrefLang="en"
                      lang="en"
                      className="inline-flex min-h-11 items-center gap-2 rounded-md bg-surface-alt px-3 text-sm font-semibold text-text"
                    >
                      <Globe />
                      English
                    </a>
                    {/* The three modes as one segmented control (the phone has no theme button). */}
                    <div
                      role="group"
                      aria-label="المظهر"
                      className="seg-track ms-auto flex rounded-[calc(var(--radius-md)+4px)] bg-surface-alt p-1"
                    >
                      {themeButtons((m, pressed) => (
                        <button
                          key={m.key}
                          type="button"
                          aria-pressed={pressed}
                          onClick={(e) => setTheme(m.key, e.currentTarget)}
                          className="min-h-11 min-w-11 rounded-md px-3 text-xs font-semibold text-text-muted aria-pressed:bg-surface aria-pressed:text-text aria-pressed:shadow-soft"
                        >
                          {m.short}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              </div>
              {/* The actions at the foot, where the thumb is. */}
              <div className="border-t border-border-soft bg-surface px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
                <div className="mx-auto grid max-w-2xl grid-cols-2 gap-2">
                  <Link
                    to="/apply"
                    className="flex min-h-12 items-center justify-center rounded-md bg-accent px-3 text-sm font-bold text-on-primary hover:bg-accent-hover"
                  >
                    قدّم الآن
                  </Link>
                  <Link
                    to="/track"
                    className="flex min-h-12 items-center justify-center rounded-md border border-border px-3 text-sm font-semibold text-text"
                  >
                    تابع طلبك
                  </Link>
                  <Link
                    to="/login"
                    className="col-span-2 flex min-h-12 items-center justify-center rounded-md border border-border px-3 text-sm font-semibold text-text"
                  >
                    بوابة الطلاب والموظفين
                  </Link>
                </div>
              </div>
            </div>
          </details>
        </div>
      </div>
    </header>
  );
}
