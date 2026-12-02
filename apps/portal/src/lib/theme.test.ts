import { afterEach, describe, expect, it, vi } from "vitest";

import { applyTheme, storedTheme } from "./theme";

/** Owner, 2026-12-02: the installed app opens warm until another mode is chosen; a browser tab
 *  still follows the OS. */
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

  it("is warm in the installed app and the system's in a browser tab", () => {
    installed(true);
    expect(storedTheme()).toBe("warm");
    installed(false);
    expect(storedTheme()).toBe("system");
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
