import type { Schemas } from "@ecst/api";

type Term = Schemas["MyTerm"];

/**
 * Hours of the courses passed, each once, by its latest pass/fail attempt (L3-004, owner
 * 2026-12-16; the server counts the same way). ``terms`` come newest first, as
 * /api/v1/me/results returns them, so the first pass/fail row seen of a course is its latest.
 */
export function latestPassedHours(terms: Term[]): number {
  const latest = new Map<string, Term["results"][number]>();
  for (const term of terms) {
    for (const row of term.results) {
      if ((row.status === "pass" || row.status === "fail") && !latest.has(row.course_code)) {
        latest.set(row.course_code, row);
      }
    }
  }
  let hours = 0;
  for (const row of latest.values()) if (row.status === "pass") hours += row.credit_hours;
  return hours;
}
