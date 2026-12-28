import { useQuery } from "@tanstack/react-query";
import { useId, useMemo, useState } from "react";

import { api, ok } from "../lib/api";
import { N, count, semester } from "../lib/format";
import { isCourseStaff } from "../lib/learning";
import { type Course, CourseFilters, courseFilters, planOf } from "./CourseFilters";
import { Select } from "./Select";
import { Notice } from "./ui";

/** The courses one may add to: taught, plus the department's for whoever runs it. */
export function useStaffedCourses() {
  const courses = useQuery({
    queryKey: ["me", "courses", "managed"],
    queryFn: async () =>
      ok(await api.GET("/api/v1/me/courses", { params: { query: { managed: true } } })) ?? [],
  });
  return { ...courses, data: courses.data?.filter(isCourseStaff) };
}

/** «تخصص المحاسبة»: the tracks a course is for, if it is not everyone's. */
const tracksOf = (c: Course) =>
  c.tracks.length > 0 && `تخصص ${c.tracks.map((t) => t.name_ar).join("، ")}`;

/** «نظم المعلومات · الفصل الثالث»: whose course it is, for its card. */
export const coursePlace = (c: Course): string =>
  [c.program_name, semester(c.level, c.semester), tracksOf(c)].filter(Boolean).join(" · ");

/** Whose course it is, after its programme: «الفصل الثالث · تخصص المحاسبة · شعبة A · 35 طالبًا». */
function detail(c: Course): string {
  return [
    semester(c.level, c.semester),
    tracksOf(c),
    `شعبة \u2068${c.section}\u2069`,
    count(c.students_count ?? 0, N.student),
  ]
    .filter(Boolean)
    .join(" · ");
}

/** «نظم المعلومات · الفصل الثالث · شعبة A · 35 طالبًا»: the students something new will reach. */
export const courseStudents = (c: Course): string =>
  [c.program_name, detail(c)].filter(Boolean).join(" · ");

/**
 * «المادة» of something new. It starts empty unless the person came from a course's page: work
 * must never land in a course nobody chose (owner, 2026-12-25). Each course says its programme,
 * semester and section, and two filters narrow the list by them, so that the work reaches the
 * students it is meant for (owner, 2026-12-28).
 */
export function CoursePick({
  value,
  onChange,
  disabled,
  allow,
}: {
  value: number | undefined;
  onChange: (offering: number | undefined) => void;
  disabled?: boolean;
  /** Only some of the person's courses, e.g. those a TA may announce to. */
  allow?: (course: Course) => boolean;
}) {
  const id = useId();
  const courses = useStaffedCourses();
  const [group, setGroup] = useState("");
  const [plan, setPlan] = useState("");
  const all = useMemo(
    () =>
      (courses.data ?? [])
        .filter((c) => !allow || allow(c))
        .sort(
          (a, b) =>
            (a.program_name ?? "").localeCompare(b.program_name ?? "", "ar") ||
            planOf(a) - planOf(b) ||
            a.code.localeCompare(b.code) ||
            a.section.localeCompare(b.section),
        ),
    [courses.data, allow],
  );

  const filters = courseFilters(all, group, plan);
  const chosen = all.find((c) => c.offering_id === value);

  const narrow = (nextGroup: string, nextPlan: string) => {
    const next = courseFilters(all, nextGroup, nextPlan);
    setGroup(next.group);
    setPlan(next.plan);
    // The chosen course never stays chosen out of sight.
    if (chosen && !next.shown.includes(chosen)) onChange(undefined);
  };

  const box =
    "block min-h-11 w-full rounded-md border border-border bg-surface px-3 text-sm font-normal text-text";
  return (
    <div className="space-y-2">
      <CourseFilters filters={filters} onChange={narrow} disabled={disabled} />
      <div>
        <span className="block text-sm font-semibold text-text">المادة</span>
        <Select
          aria-label="المادة"
          aria-describedby={chosen ? `${id}-who` : undefined}
          className={`mt-1 ${box}`}
          value={value ? String(value) : ""}
          disabled={disabled}
          onChange={(e) => onChange(Number(e.target.value) || undefined)}
        >
          <option value="">اختر المادة…</option>
          {filters.shown.map((c) => (
            <optgroup key={c.offering_id} label={c.program_name ?? "بلا برنامج"}>
              <option value={c.offering_id} data-hint={detail(c)}>
                {c.code} — {c.name_ar}
              </option>
            </optgroup>
          ))}
        </Select>
        {chosen && (
          <p id={`${id}-who`} className="mt-1.5 text-xs font-normal text-text-muted">
            {courseStudents(chosen)}
          </p>
        )}
      </div>
      {courses.isError && <Notice>تعذّر تحميل موادك. حدّث الصفحة وحاول مجددًا.</Notice>}
      {courses.isSuccess && !all.length && <Notice>لا مواد مسندة إليك في هذا الفصل.</Notice>}
    </div>
  );
}
