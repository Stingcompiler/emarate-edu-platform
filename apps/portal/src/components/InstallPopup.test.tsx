import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../lib/site", () => ({ useSiteLogo: () => "/favicon.svg" }));

// Each test loads the modules afresh: the offer and «ليس الآن» last for one page load.
async function load() {
  vi.resetModules();
  const install = await import("../lib/install");
  const { InstallPopup } = await import("./InstallPopup");
  install.listenForInstallOffer(window);
  return { InstallPopup };
}

function offer() {
  const event = new Event("beforeinstallprompt", { cancelable: true });
  return Object.assign(event, {
    prompt: vi.fn(() => Promise.resolve()),
    userChoice: Promise.resolve({ outcome: "accepted" as const }),
  });
}

const userAgent = navigator.userAgent;
function pretend(agent: string) {
  Object.defineProperty(navigator, "userAgent", { value: agent, configurable: true });
}

describe("the install popup", () => {
  beforeEach(() => pretend(userAgent));
  afterEach(() => {
    cleanup();
    pretend(userAgent);
  });

  it("asks when the browser offers the install, and installs or closes", async () => {
    const { InstallPopup } = await load();
    const { unmount } = render(<InstallPopup />);
    expect(screen.queryByRole("dialog")).toBeNull();

    const event = offer();
    act(() => void window.dispatchEvent(event));
    expect(screen.getByRole("dialog", { name: "ثبّت تطبيق بوابة الكلية" })).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "تثبيت" }));
    expect(event.prompt).toHaveBeenCalledOnce();
    expect(screen.queryByRole("dialog")).toBeNull();
    unmount();
  });

  it("«ليس الآن» closes it until the page is loaded again", async () => {
    const { InstallPopup } = await load();
    act(() => void window.dispatchEvent(offer()));
    const first = render(<InstallPopup />);
    fireEvent.click(screen.getByRole("button", { name: "ليس الآن" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    first.unmount();

    // Signed in, on the home screen: same page load, not asked again.
    const home = render(<InstallPopup />);
    expect(screen.queryByRole("dialog")).toBeNull();
    home.unmount();

    // Reloaded: asked again.
    const reloaded = await load();
    act(() => void window.dispatchEvent(offer()));
    render(<reloaded.InstallPopup />);
    expect(screen.getByRole("dialog")).toBeTruthy();
  });

  it("on an iPhone shows Safari's steps", async () => {
    pretend("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15");
    const { InstallPopup } = await load();
    render(<InstallPopup />);
    expect(screen.getByText(/إضافة إلى الشاشة الرئيسية/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "حسنًا" }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});
