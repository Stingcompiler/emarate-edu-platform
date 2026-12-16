import { useEffect, useState } from "react";
import { flushSync } from "react-dom";

import { isStandalone } from "./push";

export type Theme = "light" | "warm" | "dark" | "system";
/** What is on screen once "system" is resolved. */
export type Mode = "light" | "warm" | "dark";
/** The switch's order (owner, 2026-10-30: three modes): light → warm → dark → light. */
const NEXT: Record<Mode, Mode> = { light: "warm", warm: "dark", dark: "light" };
export const MODE_LABEL: Record<Mode, string> = {
  light: "الوضع الفاتح",
  warm: "الوضع الدافئ",
  dark: "الوضع الداكن",
};
const KEY = "ecst-theme";

/** Before anyone chooses: light in a browser tab (owner, 2026-12-16: «dark mode should not be
 *  the default» — a device set to dark opened the portal dark), and warm in the installed app
 *  (owner, 2026-12-02: «اجعل الوضع الدافئ الافتراضي في شاشة تسجيل دخول تطبيق الويب المتقدم»).
 *  Following the device stays a choice in Settings («النظام»). The same rule runs before first
 *  paint in index.html. */
export function defaultTheme(): Theme {
  return isStandalone() ? "warm" : "light";
}

export function storedTheme(): Theme {
  try {
    const value = localStorage.getItem(KEY);
    return value === "light" || value === "warm" || value === "dark" || value === "system"
      ? value
      : defaultTheme();
  } catch {
    return defaultTheme();
  }
}

/** "system" follows the OS (tokens.css media query); the others pin data-theme. The choice is
 *  kept, «system» too: in the installed app no choice means warm. */
export function applyTheme(theme: Theme): void {
  const root = document.documentElement;
  if (theme === "system") root.removeAttribute("data-theme");
  else root.setAttribute("data-theme", theme);
  try {
    localStorage.setItem(KEY, theme);
  } catch {
    /* private mode: the choice lasts for this visit */
  }
}

const EVENT = "ecst-theme-change";

type WithTransitions = Document & {
  startViewTransition?: (update: () => void) => { ready: Promise<void>; finished: Promise<void> };
};

/**
 * Runs `change` with the new mode uncovered as a circle growing from `from` — the button that was
 * pressed (docs/06 §5; owner 2026-12-15). View Transitions API: the browser keeps a picture of the
 * old page, and the new one is clipped to the circle. No circle when the person asks for less
 * motion or the browser has no such API: the mode simply changes.
 */
/** Where the last press landed, for a control that does not say which button it was (Safari does
 *  not focus a pressed button, so `document.activeElement` is the page there). */
let press: { x: number; y: number; at: number } | null = null;
if (typeof window !== "undefined")
  window.addEventListener(
    "pointerdown",
    (event) => {
      press = { x: event.clientX, y: event.clientY, at: performance.now() };
    },
    { capture: true, passive: true },
  );

/** The circle's centre: the button, else a press in the last second, else the screen's middle. */
function origin(from?: Element | null): { x: number; y: number } {
  if (from && from !== document.body && from !== document.documentElement) {
    const box = from.getBoundingClientRect();
    return { x: box.left + box.width / 2, y: box.top + box.height / 2 };
  }
  if (press && performance.now() - press.at < 1000) return { x: press.x, y: press.y };
  return { x: window.innerWidth / 2, y: window.innerHeight / 2 };
}

export function reveal(change: () => void, from?: Element | null): void {
  const doc = document as WithTransitions;
  if (
    typeof doc.startViewTransition !== "function" ||
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  ) {
    change();
    return;
  }
  const { x, y } = origin(from);
  const radius = Math.hypot(
    Math.max(x, window.innerWidth - x),
    Math.max(y, window.innerHeight - y),
  );
  const root = document.documentElement;
  // Scoped to this switch: the class turns off the browser's own cross-fade (motion.css).
  root.classList.add("theme-reveal");
  // flushSync: the new picture must already show what React draws for the new mode.
  const transition = doc.startViewTransition(() => flushSync(change));
  transition.ready
    .then(() =>
      root.animate(
        { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${radius}px at ${x}px ${y}px)`] },
        {
          duration: 450,
          easing: "cubic-bezier(0.2, 0.8, 0.2, 1)",
          pseudoElement: "::view-transition-new(root)",
        },
      ),
    )
    .catch(() => undefined);
  transition.finished.finally(() => root.classList.remove("theme-reveal")).catch(() => undefined);
}

/** The mode actually on screen ("system" resolves through the OS setting: light or dark). */
export function modeOf(theme: Theme = storedTheme()): Mode {
  if (theme !== "system") return theme;
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

/**
 * The theme, kept in step everywhere it is shown (top-bar toggle, Settings) and with the
 * OS when set to "system".
 */
export function useTheme() {
  const [theme, setThemeState] = useState<Theme>(storedTheme);
  const [mode, setMode] = useState<Mode>(() => modeOf(theme));
  useEffect(() => {
    const sync = () => {
      const t = storedTheme();
      setThemeState(t);
      setMode(modeOf(t));
    };
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    window.addEventListener(EVENT, sync);
    media.addEventListener("change", sync);
    return () => {
      window.removeEventListener(EVENT, sync);
      media.removeEventListener("change", sync);
    };
  }, []);
  /** `from`: the button pressed, where the new mode starts to show. */
  const set = (next: Theme, from?: Element | null) =>
    reveal(() => {
      applyTheme(next);
      window.dispatchEvent(new Event(EVENT));
    }, from);
  return {
    theme,
    mode,
    next: NEXT[mode],
    set,
    toggle: (from?: Element | null) => set(NEXT[mode], from),
  };
}
