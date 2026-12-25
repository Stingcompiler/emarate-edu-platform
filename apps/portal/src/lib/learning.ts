import type { Schemas } from "@ecst/api";
import { useQuery } from "@tanstack/react-query";

import { api, ok, openAfter, everyPage } from "./api";
import { count, N } from "./format";
import { ZONE, dayStart } from "./time";

export type Assignment = Schemas["Assignment"];
export type Lecture = Schemas["Lecture"];

const H = 3_600_000;
const D = 24 * H;

/** A span after «بعد»/«متأخر» (genitive dual): ساعة، ساعتين، 5 ساعات، 15 ساعة. */
const span = (n: number, one: string, two: string, few: string, many: string) =>
  n === 1 ? one : n === 2 ? two : n <= 10 ? `${n} ${few}` : `${n} ${many}`;
const hours = (n: number) => span(n, "ساعة", "ساعتين", "ساعات", "ساعة");
const minutes = (n: number) => span(n, "دقيقة", "دقيقتين", "دقائق", "دقيقة");
const days = (n: number) => span(n, "يومًا", "يومين", "أيام", "يومًا");

/** Exclusive end of the college calendar's "today and tomorrow" interval. */
export const afterTomorrow = (now: number): number => dayStart(now, 2);

/** "بعد 6 ساعات" / "متأخر يومين" / "غدًا 10:00" — short, relative, Arabic. */
export function dueLabel(iso: string, now = Date.now()): string {
  const diff = new Date(iso).getTime() - now;
  const abs = Math.abs(diff);
  if (diff < 0) {
    if (abs < H) return "انتهى الآن";
    if (abs < D) return `متأخر ${hours(Math.round(abs / H))}`;
    return `متأخر ${days(Math.round(abs / D))}`;
  }
  if (diff < H) return `بعد ${minutes(Math.max(1, Math.round(diff / 60_000)))}`;
  if (diff < D) return `بعد ${hours(Math.round(diff / H))}`;
  const time = new Date(iso).toLocaleTimeString("ar-u-nu-latn", {
    timeZone: ZONE,
    hour: "numeric",
    minute: "2-digit",
  });
  if (Date.parse(iso) < afterTomorrow(now)) return `غدًا ${time}`;
  return new Date(iso).toLocaleDateString("ar-u-nu-latn", {
    timeZone: ZONE,
    weekday: "long",
    day: "numeric",
    month: "short",
  });
}

export type TaskState = "late" | "today" | "week" | "later" | "submitted" | "graded";

export function taskState(a: Assignment, now = Date.now()): TaskState {
  if (a.mine?.graded) return "graded";
  if (a.mine) return "submitted";
  const due = new Date(a.due_at).getTime();
  // Past due and not submitted is late, inside or after the late window alike.
  if (due < now) return "late";
  if (due < dayStart(now, 1)) return "today";
  if (due - now <= 7 * D) return "week";
  return "later";
}

/** Signed, short-lived link to a private file (docs/05 §8.2), opened in a new tab. */
export function openFile(publicId: string) {
  return openAfter(async () => {
    const { data } = await api.GET("/api/v1/files/{public_id}/url", {
      params: { path: { public_id: publicId } },
    });
    return data?.url;
  });
}

export function useMyCourses() {
  return useQuery({
    queryKey: ["me", "courses"],
    queryFn: async () => ok(await api.GET("/api/v1/me/courses")) ?? [],
  });
}

/**
 * One course as the signed-in user sees it: a course they teach or study, or — for a
 * department manager/supervisor — any course of their department (`my_role: "manager"`,
 * owner 2026-09-29). `null` when the course is outside the user's reach.
 */
export function useCourse(offering?: number) {
  return useQuery({
    queryKey: ["me", "courses", offering],
    enabled: !!offering,
    queryFn: async () =>
      ok(await api.GET("/api/v1/me/courses", { params: { query: { offering } } }))?.[0] ?? null,
  });
}

/** Teaching the course or running its department — not a student, not read-only. */
export function isCourseStaff(course?: { my_role: string } | null): boolean {
  return !!course && course.my_role !== "student" && course.my_role !== "viewer";
}

export function useAssignments(offering?: number) {
  return useQuery({
    queryKey: ["assignments", offering ?? "all"],
    queryFn: async () =>
      everyPage((page) =>
        api.GET("/api/v1/assignments", { params: { query: { offering, page_size: 100, page } } }),
      ),
  });
}

/** The student's own work of this term, like «موادي»: a finished term's assignment never handed
 *  in is not late for ever. One who also teaches gets those courses' work in the same list. */
export function useMyWork() {
  const all = useAssignments();
  const courses = useMyCourses();
  const studied = new Set(
    (courses.data ?? []).filter((c) => c.my_role === "student").map((c) => c.offering_id),
  );
  return {
    data: courses.data && all.data?.filter((a) => a.studied && studied.has(a.offering)),
    isLoading: all.isLoading || courses.isLoading,
    isPending: all.isPending || courses.isPending,
    isError: all.isError || courses.isError,
    refetch: () => Promise.all([all.refetch(), courses.refetch()]),
  };
}

/** Lectures of one course, or every visible lecture with `"all"`. A course not known yet
 *  (0 / undefined while a page loads) asks nothing — never `?offering=0`. */
export function useLectures(offering?: number | "all") {
  const all = offering === "all";
  return useQuery({
    queryKey: ["lectures", all ? "all" : offering],
    enabled: all || !!offering,
    queryFn: async () =>
      everyPage((page) =>
        api.GET("/api/v1/lectures", {
          params: { query: { offering: all ? undefined : offering, page_size: 100, page } },
        }),
      ),
  });
}

/** A course keeps one colour everywhere (boards: each course its own tile colour). */
export function courseTone(code: string): "primary" | "success" | "warning" | "info" {
  const tones = ["primary", "success", "warning", "info"] as const;
  let hash = 0;
  for (const ch of code) hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;
  return tones[hash % tones.length]!;
}

export const splitCourse = (code: string): [string, string] => {
  const m = /^([A-Za-z]+)(.*)$/.exec(code);
  return m ? [m[1] ?? code, m[2] ?? ""] : [code, ""];
};

export const fmtSize = (bytes: number) =>
  bytes > 1_048_576
    ? `${(bytes / 1_048_576).toLocaleString("ar-u-nu-latn", { maximumFractionDigits: 1 })} م.ب`
    : `${Math.max(1, Math.round(bytes / 1024)).toLocaleString("ar-u-nu-latn")} ك.ب`;

/**
 * What deleting a lecture takes with it, for its confirmation (owner, 2026-11-16: «حذف محاضرة
 * يحذف كل ما بها»), from the lecture's `can` (its own page only).
 */
export function lectureGoesWith(holds: Schemas["LecturePowers"] | null | undefined): string {
  if (!holds) return "تُحذف المحاضرة بكل ما فيها. لا يمكن التراجع.";
  const parts = [
    holds.assignments ? count(holds.assignments, N.assignment) : "",
    holds.submissions ? count(holds.submissions, N.submission) + " للطلاب بدرجاتها" : "",
    holds.files ? count(holds.files, N.file) : "",
    holds.videos ? count(holds.videos, N.video) : "",
  ].filter(Boolean);
  return parts.length
    ? `تُحذف معها: ${parts.join("، ")}. لا يمكن التراجع، ويبقى في سجل العمليات من سلّم ودرجته.`
    : "تُحذف المحاضرة وموادها. لا يمكن التراجع.";
}
