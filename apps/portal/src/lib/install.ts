/** The browser's offer to install the portal as an app (Chrome, Edge, Samsung Internet).
 *
 * The browser fires `beforeinstallprompt` once, soon after the page loads. The install page is
 * opened later (from the settings, after signing in), so listening there missed it and its
 * «تثبيت التطبيق» button never appeared (owner, 2026-12-02: «لا أستطيع تثبيت الويب المتقدم»).
 * The offer is now kept from the start, for whichever page asks for it.
 */
import { useSyncExternalStore } from "react";

export type InstallPrompt = Event & {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
};

let offer: InstallPrompt | null = null;
let installed = false;
const listeners = new Set<() => void>();
const changed = () => listeners.forEach((listener) => listener());

/** Start listening; called once when the app starts (main.tsx). */
export function listenForInstallOffer(target: Window = window): void {
  target.addEventListener("beforeinstallprompt", (event) => {
    // Kept for the install page's button; the browser's own bar would show it once and lose it.
    event.preventDefault();
    offer = event as InstallPrompt;
    changed();
  });
  target.addEventListener("appinstalled", () => {
    offer = null;
    installed = true;
    changed();
  });
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** The kept offer (null when the browser made none) and whether the app was just installed. */
export function useInstallOffer(): { offer: InstallPrompt | null; installed: boolean } {
  const current = useSyncExternalStore(subscribe, () => offer);
  const done = useSyncExternalStore(subscribe, () => installed);
  return { offer: current, installed: done };
}

/** Show the browser's install dialog; true when the user accepted. An offer is used once. */
export async function install(): Promise<boolean> {
  const current = offer;
  if (!current) return false;
  offer = null;
  changed();
  try {
    await current.prompt();
    const accepted = (await current.userChoice).outcome === "accepted";
    if (accepted) {
      installed = true;
      changed();
    }
    return accepted;
  } catch {
    return false;
  }
}
