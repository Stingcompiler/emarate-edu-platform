import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, expect, it, vi } from "vitest";

import { CoursePick } from "./CoursePick";

const course = (id: number, code: string, extra: object) => ({
  offering_id: id,
  code,
  name_ar: `مادة ${code}`,
  section: "A",
  my_role: "teacher",
  program_id: 1,
  program_name: "تقنية المعلومات",
  level: 1,
  semester: 1,
  tracks: [],
  students_count: 12,
  ...extra,
});

vi.mock("../lib/api", () => ({
  api: { GET: async () => ({ data: COURSES }) },
  ok: (r: { data: unknown }) => r.data,
}));

const COURSES = [
  course(1, "IT101", {}),
  course(2, "IT201", { level: 2, tracks: [{ id: 7, name_ar: "الشبكات" }] }),
  course(3, "BA101", { program_id: 2, program_name: "إدارة الأعمال", section: "B" }),
  course(4, "BA301", { program_id: 2, program_name: "إدارة الأعمال", my_role: "student" }),
];

afterEach(cleanup);

function Form() {
  const [value, setValue] = useState<number | undefined>();
  return (
    <QueryClientProvider client={new QueryClient()}>
      <CoursePick value={value} onChange={setValue} />
      <output>{value ?? "لا شيء"}</output>
    </QueryClientProvider>
  );
}

const field = (name: string) => screen.getByRole("combobox", { name });
const options = (name: string) => {
  fireEvent.click(field(name));
  return screen.getAllByRole("option").map((o) => o.textContent);
};
const pick = (name: string, option: RegExp) => {
  fireEvent.click(field(name));
  fireEvent.click(screen.getByRole("option", { name: option }));
};

it("says each course's programme and semester, and narrows by them (owner, 2026-12-28)", async () => {
  render(<Form />);
  await screen.findByRole("combobox", { name: "التخصص" });

  pick("المادة", /IT101/);
  expect(screen.getByText(/تقنية المعلومات · الفصل الأول · شعبة .*A.* · 12 طالبًا/)).toBeTruthy();

  // Another programme: its courses alone, and the course out of sight is no longer chosen.
  pick("التخصص", /^إدارة الأعمال$/);
  expect(screen.getByRole("status").textContent).toBe("لا شيء");
  const left = options("المادة");
  expect(left.some((o) => o?.includes("BA101"))).toBe(true);
  expect(left.some((o) => o?.includes("IT101") || o?.includes("BA301"))).toBe(false);
});

it("a track's list keeps the common courses, and a semester narrows further", async () => {
  render(<Form />);
  await screen.findByRole("combobox", { name: "التخصص" });
  pick("التخصص", /تخصص الشبكات/);
  pick("الفصل الدراسي", /الفصل الثالث/);
  pick("المادة", /IT201/);
  expect(screen.getByRole("status").textContent).toBe("2");
  // The programme changes to one without that semester: the filter does not leave it empty.
  pick("التخصص", /^إدارة الأعمال$/);
  expect(options("المادة").some((o) => o?.includes("BA101"))).toBe(true);
});
