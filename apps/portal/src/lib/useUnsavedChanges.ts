import { useCallback, useEffect, useRef, useState } from "react";
import { useBlocker } from "react-router";

import { useConfirm } from "../components/Confirm";

const MESSAGE = "لديك تعديلات لم تُحفظ بعد، وستضيع إن غادرت الصفحة.";

/** Every form on screen with unsaved work. A page may hold several (settings, the structure). */
const unsaved = new Set<object>();

/**
 * Asks before leaving a page with unsaved work, once for the whole portal: the router takes one
 * blocker at a time, and a page may hold several forms. Mounted at the router's root (main.tsx).
 */
export function LeaveGuard() {
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      unsaved.size > 0 && currentLocation.pathname !== nextLocation.pathname,
  );
  const confirm = useConfirm();
  useEffect(() => {
    if (blocker.state !== "blocked") return;
    void confirm({
      title: "مغادرة دون حفظ؟",
      body: MESSAGE,
      confirm: "مغادرة وتجاهل التعديلات",
      cancel: "البقاء",
    }).then((leave) => (leave ? blocker.proceed() : blocker.reset()));
  }, [blocker, confirm]);
  return null;
}

/**
 * Guards an editor's unsaved work (review 2026-09-29, S7): leaving inside the portal asks
 * first, closing or reloading the tab warns. Put `onInput` on the editor's wrapper — any
 * typing, selecting or ticking inside marks it edited — and call `saved()` once the server
 * accepted it (before navigating away). Mark parts that save on their own, and searches, with
 * `data-saves-itself`. A form that knows its own changes passes them in instead.
 */
export function useUnsavedChanges(computed?: boolean) {
  const form = useRef({}).current;
  const [edited, setDirty] = useState(false);
  const dirty = computed ?? edited;
  useEffect(() => {
    if (!dirty) return;
    unsaved.add(form);
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => {
      unsaved.delete(form);
      window.removeEventListener("beforeunload", warn);
    };
  }, [dirty, form]);
  // A change made with a button (a Segmented choice) rather than typing.
  const changed = useCallback(() => setDirty(true), []);
  const onInput = useCallback((event: { target: EventTarget }) => {
    const target = event.target as HTMLElement;
    // Uploads and parts that save themselves (questions, resources) aren't pending edits.
    if ((target as HTMLInputElement).type === "file" || target.closest?.("[data-saves-itself]"))
      return;
    setDirty(true);
  }, []);
  // At once, not on the next render: the caller navigates away right after.
  const saved = useCallback(() => {
    unsaved.delete(form);
    setDirty(false);
  }, [form]);
  return { dirty, onInput, changed, saved };
}
