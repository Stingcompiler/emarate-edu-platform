import { useId } from "react";

import { fromPlanSemester } from "../lib/format";

const LEVELS = ["الأول", "الثاني", "الثالث", "الرابع", "الخامس"];
const IN_LEVEL = { 1: "الأول", 2: "الثاني" } as const;

/** «المستوى الثاني — الفصل الدراسي الأول»: where semester ``n`` of the plan sits. */
export function placeOf(n: number): string {
  const { level, semester } = fromPlanSemester(n);
  return `المستوى ${LEVELS[level - 1] ?? level} — الفصل الدراسي ${IN_LEVEL[semester]}`;
}

/**
 * The student's semester of the plan, listed under its level (owner, 2026-12-06: some students
 * take the level for the semester, so the level shows before the pick and again after it).
 * A level holds two semesters; the one not taught in the current term cannot be picked.
 */
export function SemesterPicker({
  levels,
  open,
  value,
  onChange,
  error,
}: {
  /** How many levels the student's programme has. */
  levels: number;
  /** The semesters taught now; ``null`` = every one of the plan. */
  open: number[] | null;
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
        الفصل الدراسي ليس المستوى: كل مستوى فيه فصلان. اختر الفصل الذي تدرسه الآن تحت مستواك.
      </p>
      <ul className="mt-3 space-y-2">
        {Array.from({ length: count }, (_, i) => i + 1).map((level) => (
          <li key={level} className="flex items-center gap-3">
            <span className="w-28 shrink-0 text-sm font-semibold text-text">
              المستوى {LEVELS[level - 1]}
            </span>
            <span className="grid flex-1 grid-cols-2 gap-2">
              {[2 * level - 1, 2 * level].map((n) => {
                const closed = open !== null && !open.includes(n);
                const chosen = value === n;
                return (
                  <button
                    key={n}
                    type="button"
                    role="radio"
                    aria-checked={chosen}
                    aria-label={`الفصل ${n}، ${placeOf(n)}${closed ? "، لا يُدرَّس الآن" : ""}`}
                    disabled={closed}
                    onClick={() => onChange(n)}
                    className={`min-h-11 rounded-xl border text-sm font-semibold outline-none transition-colors focus-visible:shadow-[0_0_0_2px_var(--focus-ring)] ${
                      chosen
                        ? "border-primary bg-primary text-text-inverse"
                        : closed
                          ? "cursor-not-allowed border-border-soft bg-surface-alt text-text-muted opacity-60"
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
      {open !== null && (
        <p className="mt-2 text-xs text-text-muted">
          الفصول الباهتة لا تُدرَّس في الفصل الدراسي الجاري.
        </p>
      )}
      {value !== null && (
        <p
          role="status"
          className="mt-3 rounded-xl bg-success-soft px-3 py-2.5 text-sm font-semibold text-success-strong"
        >
          أنت في {placeOf(value)} (الفصل {value.toLocaleString("ar-u-nu-latn")} من برنامجك).
        </p>
      )}
      {error && <p className="mt-2 text-xs text-danger-strong">{error}</p>}
    </div>
  );
}
