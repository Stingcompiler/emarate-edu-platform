import { afterEach, describe, expect, it, vi } from "vitest";

import { applyTheme, reveal, storedTheme } from "./theme";

/** Owner, 2026-12-02: the installed app opens warm until another mode is chosen; 2026-12-16: a
 *  browser tab opens light, not dark (following the device is a choice in Settings). */
function installed(yes: boolean) {
  vi.stubGlobal(
    "matchMedia",
    vi.fn((query: string) => ({
      matches: yes && query === "(display-mode: standalone)",
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    })),
  );
}

describe("the default theme", () => {
  afterEach(() => {
    localStorage.clear();
    vi.unstubAllGlobals();
  });

  it("is warm in the installed app and light in a browser tab, never the device's dark", () => {
    installed(true);
    expect(storedTheme()).toBe("warm");
    installed(false);
    expect(storedTheme()).toBe("light");
  });

  it("gives way to a choice, «system» included", () => {
    installed(true);
    applyTheme("light");
    expect(storedTheme()).toBe("light");
    applyTheme("system");
    expect(storedTheme()).toBe("system");
    expect(document.documentElement.hasAttribute("data-theme")).toBe(false);
  });
});

/** The circle that uncovers a new mode (docs/06 §5) never stands between a person and the change. */
describe("reveal", () => {
  const doc = document as unknown as { startViewTransition?: unknown };
  function motion(reduced: boolean) {
    vi.stubGlobal(
      "matchMedia",
      vi.fn((query: string) => ({
        matches: reduced && query === "(prefers-reduced-motion: reduce)",
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      })),
    );
  }
  afterEach(() => {
    delete doc.startViewTransition;
    vi.unstubAllGlobals();
  });

  it("changes at once in a browser without View Transitions", () => {
    motion(false);
    const change = vi.fn();
    reveal(change, document.body);
    expect(change).toHaveBeenCalledOnce();
  });

  it("changes at once, without a transition, when less motion is asked for", () => {
    motion(true);
    const start = vi.fn();
    doc.startViewTransition = start;
    const change = vi.fn();
    reveal(change, document.body);
    expect(change).toHaveBeenCalledOnce();
    expect(start).not.toHaveBeenCalled();
  });

  it("goes through a view transition otherwise", () => {
    motion(false);
    const done = Promise.resolve();
    const start = vi.fn((update: () => void) => {
      update();
      return { ready: new Promise<void>(() => {}), finished: done };
    });
    doc.startViewTransition = start;
    const change = vi.fn();
    reveal(change, document.body);
    expect(start).toHaveBeenCalledOnce();
    expect(change).toHaveBeenCalledOnce();
    expect(document.documentElement.classList.contains("theme-reveal")).toBe(true);
  });
});

describe("reveal's centre", () => {
  afterEach(() => {
    delete (document as unknown as { startViewTransition?: unknown }).startViewTransition;
    vi.unstubAllGlobals();
  });

  it("starts at the last press when the pressed button is unknown (Safari)", async () => {
    vi.stubGlobal(
      "matchMedia",
      vi.fn(() => ({ matches: false, addEventListener: vi.fn(), removeEventListener: vi.fn() })),
    );
    const animate = vi.fn();
    document.documentElement.animate = animate;
    let ready!: () => void;
    (document as unknown as { startViewTransition: unknown }).startViewTransition = (
      update: () => void,
    ) => {
      update();
      return { ready: new Promise<void>((r) => (ready = r)), finished: Promise.resolve() };
    };
    window.dispatchEvent(new MouseEvent("pointerdown", { clientX: 40, clientY: 70 }));
    reveal(() => undefined, document.body);
    ready();
    await Promise.resolve();
    await Promise.resolve();
    const frames = animate.mock.calls[0]![0] as { clipPath: string[] };
    expect(frames.clipPath[0]).toBe("circle(0px at 40px 70px)");
  });
});
