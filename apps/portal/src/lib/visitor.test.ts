import { expect, it } from "vitest";

import { ADMISSION_PRESET } from "./admissionPreset";
import { NATIONALITIES } from "./nationalities";
import { type Field, fieldsOf, formatProblem } from "./visitor";

const of = (type: Field["type"], more: Partial<Field> = {}): Field => ({
  key: "k",
  label: "ك",
  type,
  ...more,
});

it("says what is wrong with an answer's shape in the server's words, and nothing of an empty one", () => {
  for (const type of ["text", "phone", "email", "number", "money"] as const)
    expect(formatProblem(of(type, { pattern: "[0-9]+" }), "")).toBeNull();
  const phone = of("phone");
  for (const good of ["+249912345678", "0912345678", "00971501234567", "+966 50 123 4567"])
    expect(formatProblem(phone, good), good).toBeNull();
  for (const bad of ["0501234567", "12345", "هاتفي"])
    expect(formatProblem(phone, bad), bad).toBe("Invalid phone number.");
  expect(formatProblem(of("email"), "a@b")).toBe("Invalid email.");
  expect(formatProblem(of("number", { min: 0, max: 100 }), 101)).toBe("Out of range.");
  expect(formatProblem(of("money"), "abc")).toBe("Must be an amount.");
  // A pattern written for the server's language is left to the server.
  expect(formatProblem(of("text", { pattern: "(?P<n>[0-9]+)" }), "x")).toBeNull();
});

it("the ready-made form's own examples pass its own checks", () => {
  for (const field of fieldsOf(ADMISSION_PRESET))
    if (field.example) expect(formatProblem(field, field.example), field.key).toBeNull();
});

it("every nationality is listed once and fits the student record", () => {
  expect(new Set(NATIONALITIES).size).toBe(NATIONALITIES.length);
  expect(NATIONALITIES.length).toBeGreaterThan(190);
  expect(NATIONALITIES).toEqual(expect.arrayContaining(["إماراتي", "هندي", "أخرى"]));
  // The form editor joins the options with «،».
  for (const name of NATIONALITIES) expect(name).toMatch(/^[^،]{2,60}$/);
});
