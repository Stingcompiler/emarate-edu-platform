import { useId } from "react";

import { fromPlanSemester } from "../lib/format";

const LEVELS = ["الأول", "الثاني", "الثالث", "الرابع", "الخامس"];

/**
 * «المستوى الثاني — الفصل 3»: the level and the plan's semester, nothing more (owner,
 * 2026-12-07: never «الفصل الأول في المستوى» — a second numbering only confuses the student).
 */
export function placeOf(n: number): string {
  const { level } = fromPlanSemester(n);
  return `المستوى ${LEVELS[level - 1] ?? level} — الفصل ${n.toLocaleString("ar-u-nu-latn")}`;
}

/**
 * The student's semester of the plan, listed under its level (owner, 2026-12-06: some students
 * take the level for the semester, so the level shows before the pick and again after it).
 * A level holds two semesters, and every semester of the plan may be picked (2026-12-07).
 */
export function SemesterPicker({
  levels,
  value,
  onChange,
  error,
}: {
  /** How many levels the student's programme has. */
  levels: number;
  value: number | null;
  onChange: (semester: number) => void;
  error?: string;
}) {
  const id = useId();
  const count = Math.min(Math.max(levels, 1), 5);
  return (
    <div role="radiogroup" aria-labelledby={`${id}-label`} className="px-4 py-3">
      <span id={`${id}-label`} className="block text-xs text-text-muted">
        الفصل الدراسي
      </span>
      <p className="mt-1 text-xs leading-relaxed text-text-muted">
        اختر الفصل الذي تدرسه الآن، وسيظهر مستواك.
      </p>
      <ul className="mt-3 space-y-2">
        {Array.from({ length: count }, (_, i) => i + 1).map((level) => (
          <li key={level} className="flex items-center gap-3">
            <span className="w-28 shrink-0 text-sm font-semibold text-text">
              المستوى {LEVELS[level - 1]}
            </span>
            <span className="grid flex-1 grid-cols-2 gap-2">
              {[2 * level - 1, 2 * level].map((n) => {
                const chosen = value === n;
                return (
                  <button
                    key={n}
                    type="button"
                    role="radio"
                    aria-checked={chosen}
                    aria-label={placeOf(n)}
                    onClick={() => onChange(n)}
                    className={`min-h-11 rounded-xl border text-sm font-semibold outline-none transition-colors focus-visible:shadow-[0_0_0_2px_var(--focus-ring)] ${
                      chosen
                        ? "border-primary bg-primary text-text-inverse"
                        : "border-border bg-surface text-text hover:border-primary"
                    }`}
                  >
                    الفصل {n.toLocaleString("ar-u-nu-latn")}
                  </button>
                );
              })}
            </span>
          </li>
        ))}
      </ul>
      {value !== null && (
        <p
          role="status"
          className="mt-3 rounded-xl bg-success-soft px-3 py-2.5 text-sm font-semibold text-success-strong"
        >
          {placeOf(value)}
        </p>
      )}
      {error && <p className="mt-2 text-xs text-danger-strong">{error}</p>}
    </div>
  );
}
