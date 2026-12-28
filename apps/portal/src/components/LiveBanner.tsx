import { type Session, joinLabel, meetingNow } from "../lib/live";
import { Go } from "./Go";

/**
 * «بث مباشر الآن» — one look everywhere (board: navy with a red dot; review 2026-09-29).
 * The dot pulses gently; reduced motion stills it (motion.css).
 */
export function LiveBanner({
  session,
  now,
  title,
  meta,
}: {
  session: Session;
  now: number;
  title: string;
  meta?: string;
}) {
  // Straight to the meeting; who only follows the course sees the session on its page.
  const meeting = meetingNow(session, now);
  return (
    <Go
      to="/live"
      href={meeting}
      className="flex items-center gap-3 rounded-lg bg-header p-4 text-white shadow-sm hover:opacity-95"
    >
      <span className="relative grid size-3 shrink-0 place-items-center" aria-hidden>
        {/* ui-allow: the live indicator, the only moving dot on a page */}
        <span className="absolute size-3 motion-safe:animate-ping rounded-full bg-danger opacity-60" />
        <span className="relative size-2.5 rounded-full bg-danger" />
      </span>
      <span className="min-w-0 flex-1">
        <b className="block text-xs text-navy-100">بث مباشر الآن</b>
        <span className="line-clamp-2 font-semibold">{title}</span>
        {meta && <span className="block truncate text-xs text-navy-100">{meta}</span>}
      </span>
      <span className="inline-flex min-h-11 shrink-0 items-center rounded-md bg-white px-4 text-sm font-bold text-navy-700">
        {meeting ? joinLabel(session) : "صفحة البث"}
      </span>
    </Go>
  );
}
