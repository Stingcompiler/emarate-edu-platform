import { useCallback, useEffect, useRef, useState } from "react";
import { type NavigateFunction, useLocation, useNavigate, useNavigationType } from "react-router";

/**
 * What a list was showing, kept with its entry in the browser's history (UX audit 2026-12-23):
 * opening a record and coming back finds the same search, filters and page.
 *
 * - Filters, tabs and page numbers live in the address, so a filtered list can also be linked to.
 * - What was typed in a search stays out of the address (it is usually a person's name, number or
 *   email, and addresses end up in histories and logs): it is kept in the entry's state.
 *
 * Following a link to the bare page (the sidebar) starts afresh.
 */
type Place = "address" | "state";
type Change = { place: Place; key: string; value: string | null };
type EntryState = { kept?: Record<string, string> } | null;

const changes: Change[] = [];

/** Changes made in one go (a filter and «back to page 1») are written together. */
function keep(change: Change, navigate: NavigateFunction) {
  changes.push(change);
  if (changes.length > 1) return;
  const path = window.location.pathname;
  queueMicrotask(() => {
    const all = changes.splice(0);
    if (window.location.pathname !== path) return;
    const search = new URLSearchParams(window.location.search);
    // The router's own state of this entry, whatever else a page put there.
    const state = (window.history.state as { usr?: EntryState } | null)?.usr ?? null;
    const kept = { ...state?.kept };
    for (const { place, key, value } of all) {
      if (place === "address") {
        if (value === null) search.delete(key);
        else search.set(key, value);
      } else if (value === null) delete kept[key];
      else kept[key] = value;
    }
    void navigate(
      { search: search.toString(), hash: window.location.hash },
      { replace: true, state: { ...state, kept } },
    );
  });
}

function useKeptValue(place: Place, key: string) {
  const location = useLocation();
  const type = useNavigationType();
  const navigate = useNavigate();
  const given =
    place === "address"
      ? new URLSearchParams(location.search).get(key)
      : ((location.state as EntryState)?.kept?.[key] ?? null);
  const [value, setValue] = useState(given);
  // The same page reached again (a link to another filter, the back button): show what that
  // entry says. Our own writes replace the entry, and typing may already be ahead of them.
  const seen = useRef({ key: location.key, path: location.pathname });
  useEffect(() => {
    const before = seen.current;
    if (before.key === location.key) return;
    seen.current = { key: location.key, path: location.pathname };
    if (type !== "REPLACE" && before.path === location.pathname) setValue(given);
  }, [location.key, location.pathname, type, given]);
  const set = useCallback(
    (next: string | null) => {
      setValue(next);
      keep({ place, key, value: next }, navigate);
    },
    [place, key, navigate],
  );
  return [value, set] as const;
}

/** A filter or tab in the address. ``allowed`` turns anything else in it into ``initial``. */
export function useKept<T extends string>(key: string, initial: T, allowed?: readonly T[]) {
  const [raw, setRaw] = useKeptValue("address", key);
  const value = raw === null || (allowed && !allowed.includes(raw as T)) ? initial : (raw as T);
  const set = useCallback((next: T) => setRaw(next === initial ? null : next), [setRaw, initial]);
  return [value, set] as const;
}

/** A numeric filter in the address (a department, a level): absent means «all». */
export function useKeptNumber(key: string) {
  const [raw, setRaw] = useKeptValue("address", key);
  const value = raw && Number.isFinite(Number(raw)) ? Number(raw) : undefined;
  const set = useCallback(
    (next: number | undefined) => setRaw(next === undefined ? null : String(next)),
    [setRaw],
  );
  return [value, set] as const;
}

/** The page a list is on. */
export function useKeptPage(key = "page") {
  const [kept, setKept] = useKeptNumber(key);
  const page = kept && Number.isInteger(kept) && kept > 1 ? kept : 1;
  const set = useCallback((next: number) => setKept(next > 1 ? next : undefined), [setKept]);
  return [page, set] as const;
}

/** What was typed in a search: kept with the entry, never in the address. */
export function useKeptText(key = "q") {
  const [raw, setRaw] = useKeptValue("state", key);
  const set = useCallback((next: string) => setRaw(next || null), [setRaw]);
  return [raw ?? "", set] as const;
}

/** The pages behind this one, by their place in the history. */
const trail: string[] = [];

/** Follows the history for ``stepsBackTo``. Once, at the router's root. */
export function useTrail() {
  const { key, pathname } = useLocation();
  const type = useNavigationType();
  useEffect(() => {
    const at = (window.history.state as { idx?: number } | null)?.idx ?? 0;
    trail[at] = pathname;
    if (type === "PUSH") trail.length = at + 1;
  }, [key, pathname, type]);
}

/**
 * How many steps back the page at ``path`` is, or 0 when it is not behind this one. The page's
 * own way back («سجل الطلاب») then returns to the list as it was left, not to a fresh one.
 */
export function stepsBackTo(path: string): number {
  const at = (window.history.state as { idx?: number } | null)?.idx ?? 0;
  for (let i = at - 1; i >= 0; i--) if (trail[i] === path) return at - i;
  return 0;
}
