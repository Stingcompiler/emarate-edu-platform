/**
 * Where a student stopped while creating an account, kept for this tab only: they leave the page
 * to read the code in their email, and a phone may reload it on the way back (2026-12-24).
 * Never holds the code or the password. It ends after half an hour, or with the tab, because a
 * lab's computer is shared.
 */
const KEY = "app:registration";
export const KEPT_FOR = 30 * 60_000;

export type KeptRegistration = {
  step: "code" | "password";
  requestId: string;
  number: string;
  name: string;
  program: string;
  semester: number | null;
  email: string;
  /** When the code was sent, or accepted. */
  at: number;
};

export function readRegistration(): KeptRegistration | null {
  try {
    const kept = JSON.parse(sessionStorage.getItem(KEY) ?? "null") as KeptRegistration | null;
    if (!kept?.requestId || (kept.step !== "code" && kept.step !== "password")) return null;
    if (Date.now() - kept.at < KEPT_FOR) return kept;
    keepRegistration(null);
    return null;
  } catch {
    return null;
  }
}

export function keepRegistration(kept: KeptRegistration | null): void {
  try {
    if (kept) sessionStorage.setItem(KEY, JSON.stringify(kept));
    else sessionStorage.removeItem(KEY);
  } catch {
    /* storage blocked: the page works, it only cannot be continued after a reload */
  }
}
