import { expect, test } from "vitest";

import { nextSection, sectionsOf } from "./sections";

const open = [
  { course: 1, section: "B" },
  { course: 1, section: "a" },
  { course: 2, section: "B" },
];

test("a course opens as A, then as the first letter it has not used", () => {
  expect(nextSection(3, open)).toBe("A");
  expect(nextSection(1, open)).toBe("C");
  expect(nextSection(2, open)).toBe("A");
});

test("the sections of one course only", () => {
  expect(sectionsOf(1, open)).toEqual(["B", "a"]);
  expect(sectionsOf(3, open)).toEqual([]);
});
