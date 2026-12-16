import type { Schemas } from "@ecst/api";
import { describe, expect, it } from "vitest";
import { latestPassedHours } from "./results";

type Term = Schemas["MyTerm"];

const row = (course_code: string, status: string, credit_hours = 3) =>
  ({ course_code, status, credit_hours }) as Term["results"][number];
const term = (...results: Term["results"]) => ({ results }) as Term;

describe("latestPassedHours (L3-004)", () => {
  it("counts a retaken course once, by its latest attempt", () => {
    const terms = [
      term(row("IT101", "pass"), row("IT150", "pass"), row("IT151", "fail")), // newest
      term(row("IT101", "fail"), row("IT150", "pass"), row("IT151", "pass"), row("IT152", "pass")),
    ];
    // IT101, IT150 and IT152 passed last; IT151 failed last.
    expect(latestPassedHours(terms)).toBe(9);
  });

  it("skips rows that are not pass or fail", () => {
    const terms = [term(row("IT101", "absent")), term(row("IT101", "pass", 2))];
    expect(latestPassedHours(terms)).toBe(2);
  });
});
