import type { Schemas } from "@ecst/api";
import { useQuery } from "@tanstack/react-query";
import { useId, useMemo, useState } from "react";

import { api, ok } from "../lib/api";
import { N, count, planSemester, semester, semesterName } from "../lib/format";
import { isCourseStaff } from "../lib/learning";
import { Select } from "./Select";
import { Notice } from "./ui";

type Course = Schemas["MyCourse"];

/** The courses one may add to: taught, plus the department's for whoever runs it. */
export function useStaffedCourses() {
  const courses = useQuery({
    queryKey: ["me", "courses", "managed"],
    queryFn: async () =>
      ok(await api.GET("/api/v1/me/courses", { params: { query: { managed: true } } })) ?? [],
  });
  return { ...courses, data: courses.data?.filter(isCourseStaff) };
}

const planOf = (c: Course) => planSemester(c.level, c.semester);

/** Whose course it is, after its programme: «الفصل الثالث · تخصص المحاسبة · شعبة A · 35 طالبًا». */
function detail(c: Course): string {
  return [
    semester(c.level, c.semester),
    c.tracks.length > 0 && `تخصص ${c.tracks.map((t) => t.name_ar).join("، ")}`,
    `شعبة \u2068${c.section}\u2069`,
    count(c.students_count ?? 0, N.student),
  ]
    .filter(Boolean)
    .join(" · ");
}

/** «نظم المعلومات · الفصل الثالث · شعبة A · 35 طالبًا»: the students something new will reach. */
export const courseStudents = (c: Course): string =>
  [c.program_name, detail(c)].filter(Boolean).join(" · ");

/** «5»: a programme's courses. «5/3»: what its track 3 studies, the common ones included. */
function takes(c: Course, group: string): boolean {
  if (!group) return true;
  const [program, track] = group.split("/");
  if (String(c.program_id) !== program) return false;
  return !track || !c.tracks.length || c.tracks.some((t) => String(t.id) === track);
}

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

  // A programme, and under it the tracks its courses name.
  const groups = new Map<string, string>();
  for (const c of all) {
    if (c.program_id == null) continue;
    groups.set(String(c.program_id), c.program_name ?? "");
  }
  for (const c of all)
    for (const t of c.tracks)
      groups.set(`${c.program_id}/${t.id}`, `${c.program_name} — تخصص ${t.name_ar}`);
  const groupOptions = [...groups].sort((a, b) => a[1].localeCompare(b[1], "ar"));
  const inGroup = all.filter((c) => takes(c, group));
  const plans = [...new Set(inGroup.map(planOf))].sort((a, b) => a - b);
  const shown = inGroup.filter((c) => !plan || String(planOf(c)) === plan);
  const chosen = all.find((c) => c.offering_id === value);

  const narrow = (nextGroup: string, nextPlan: string) => {
    const left = all.filter((c) => takes(c, nextGroup));
    // A semester the other programme does not have here would leave an empty list.
    const kept = left.some((c) => String(planOf(c)) === nextPlan) ? nextPlan : "";
    setGroup(nextGroup);
    setPlan(kept);
    // The chosen course never stays chosen out of sight.
    if (chosen && !left.some((c) => c === chosen && (!kept || String(planOf(c)) === kept)))
      onChange(undefined);
  };

  const byGroup = groupOptions.length > 1;
  const byPlan = plans.length > 1 || !!plan;
  const box =
    "block min-h-11 w-full rounded-md border border-border bg-surface px-3 text-sm font-normal text-text";
  return (
    <div className="space-y-2">
      {(byGroup || byPlan) && (
        <div className={`grid gap-2 ${byGroup && byPlan ? "grid-cols-2" : ""}`}>
          {byGroup && (
            <label className="block min-w-0 text-xs font-normal text-text-muted">
              التخصص
              <Select
                aria-label="التخصص"
                className={`mt-1 ${box}`}
                value={group}
                disabled={disabled}
                onChange={(e) => narrow(e.target.value, plan)}
              >
                <option value="">كل التخصصات</option>
                {groupOptions.map(([key, name]) => (
                  <option key={key} value={key}>
                    {name}
                  </option>
                ))}
              </Select>
            </label>
          )}
          {byPlan && (
            <label className="block min-w-0 text-xs font-normal text-text-muted">
              الفصل الدراسي
              <Select
                aria-label="الفصل الدراسي"
                className={`mt-1 ${box}`}
                value={plan}
                disabled={disabled}
                onChange={(e) => narrow(group, e.target.value)}
              >
                <option value="">كل الفصول</option>
                {plans.map((n) => (
                  <option key={n} value={n}>
                    {semesterName(n)}
                  </option>
                ))}
              </Select>
            </label>
          )}
        </div>
      )}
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
          {shown.map((c) => (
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
