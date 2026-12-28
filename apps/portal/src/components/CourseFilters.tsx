import type { Schemas } from "@ecst/api";

import { planSemester, semesterName } from "../lib/format";
import { Select } from "./Select";

export type Course = Schemas["MyCourse"];

export const planOf = (c: Course) => planSemester(c.level, c.semester);

/** «5»: a programme's courses. «5/3»: what its track 3 studies, the common ones included. */
function takes(c: Course, group: string): boolean {
  if (!group) return true;
  const [program, track] = group.split("/");
  if (String(c.program_id) !== program) return false;
  return !track || !c.tracks.length || c.tracks.some((t) => String(t.id) === track);
}

/**
 * The person's courses narrowed by programme (or one track of it) and by semester (owner,
 * 2026-12-28). A choice these courses do not have counts as none, so the list is never empty:
 * a semester the other programme lacks, or an address kept from another term.
 */
export function courseFilters(all: Course[], group: string, plan: string) {
  const groups = new Map<string, string>();
  for (const c of all) {
    if (c.program_id == null) continue;
    groups.set(String(c.program_id), c.program_name ?? "");
    for (const t of c.tracks)
      groups.set(`${c.program_id}/${t.id}`, `${c.program_name} — تخصص ${t.name_ar}`);
  }
  const chosenGroup = groups.has(group) ? group : "";
  const inGroup = all.filter((c) => takes(c, chosenGroup));
  const plans = [...new Set(inGroup.map(planOf))].sort((a, b) => a - b);
  const chosenPlan = plans.some((n) => String(n) === plan) ? plan : "";
  return {
    group: chosenGroup,
    plan: chosenPlan,
    groups: [...groups].sort((a, b) => a[1].localeCompare(b[1], "ar")),
    plans,
    shown: inGroup.filter((c) => !chosenPlan || String(planOf(c)) === chosenPlan),
  };
}

/** «التخصص» and «الفصل الدراسي», each where there is more than one to choose from. */
export function CourseFilters({
  filters: { group, plan, groups, plans },
  onChange,
  disabled,
  always = false,
}: {
  filters: ReturnType<typeof courseFilters>;
  onChange: (group: string, plan: string) => void;
  disabled?: boolean;
  /** Also with a single choice. */
  always?: boolean;
}) {
  const byGroup = groups.length > (always ? 0 : 1);
  const byPlan = plans.length > (always ? 0 : 1) || !!plan;
  if (!byGroup && !byPlan) return null;
  const box =
    "mt-1 block min-h-11 w-full rounded-md border border-border bg-surface px-3 text-sm font-normal text-text";
  const label = "block min-w-0 text-xs font-normal text-text-muted";
  return (
    <div className={`grid gap-2 ${byGroup && byPlan ? "grid-cols-2" : ""}`} data-course-filters>
      {byGroup && (
        <label className={label}>
          التخصص
          <Select
            aria-label="التخصص"
            className={box}
            value={group}
            disabled={disabled}
            onChange={(e) => onChange(e.target.value, plan)}
          >
            <option value="">كل التخصصات</option>
            {groups.map(([key, name]) => (
              <option key={key} value={key}>
                {name}
              </option>
            ))}
          </Select>
        </label>
      )}
      {byPlan && (
        <label className={label}>
          الفصل الدراسي
          <Select
            aria-label="الفصل الدراسي"
            className={box}
            value={plan}
            disabled={disabled}
            onChange={(e) => onChange(group, e.target.value)}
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
  );
}
