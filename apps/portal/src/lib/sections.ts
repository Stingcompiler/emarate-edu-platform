type Opened = { course: number; section: string };

const LETTERS = [..."ABCDEFGHIJKLMNOPQRSTUVWXYZ"];

/** The sections of a course already open this term, in order. */
export const sectionsOf = (course: number, offerings: Opened[]) =>
  offerings
    .filter((o) => o.course === course)
    .map((o) => o.section)
    .sort();

/** The section a course opens as: A, or the first letter no section of it has this term. */
export function nextSection(course: number, offerings: Opened[]): string {
  const taken = new Set(sectionsOf(course, offerings).map((s) => s.trim().toUpperCase()));
  return LETTERS.find((letter) => !taken.has(letter)) ?? String(taken.size + 1);
}
