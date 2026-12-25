import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, expect, it } from "vitest";

import { DateField, isoOf } from "./DateField";

afterEach(cleanup);

function Form({ start = "" }: { start?: string }) {
  const [value, setValue] = useState(start);
  return (
    <>
      <DateField label="البداية" value={value} onChange={setValue} />
      <output>{value || "—"}</output>
      <button onClick={() => setValue("")}>مسح</button>
    </>
  );
}
const type = (name: string, value: string) =>
  fireEvent.change(screen.getByRole("textbox", { name }), { target: { value } });

it("reads day, month by name, year in that order", () => {
  render(<Form start="2026-09-05" />);
  const group = screen.getByRole("group", { name: "البداية" });
  const [day, year] = screen.getAllByRole("textbox") as HTMLInputElement[];
  expect([day!.value, year!.value]).toEqual(["5", "2026"]);
  expect(group.textContent).toContain("سبتمبر");
});

it("gives a date only when it is whole, keeps what is typed, and takes Arabic digits", () => {
  render(<Form start="2026-09-05" />);
  type("السنة", "٢٠٢");
  expect(screen.getByText("—")).toBeTruthy();
  expect((screen.getByRole("textbox", { name: "اليوم" }) as HTMLInputElement).value).toBe("5");
  type("السنة", "٢٠٢٧");
  expect(screen.getByText("2027-09-05")).toBeTruthy();
  type("اليوم", "31");
  expect(screen.getByRole("alert").textContent).toContain("لا يوجد هذا اليوم");
  expect(screen.getByText("—")).toBeTruthy();
});

it("empties with its form", () => {
  render(<Form start="2026-09-05" />);
  fireEvent.click(screen.getByText("مسح"));
  expect((screen.getByRole("textbox", { name: "اليوم" }) as HTMLInputElement).value).toBe("");
});

it("knows the days of a month", () => {
  expect(isoOf({ day: "29", month: "2", year: "2028" })).toBe("2028-02-29");
  expect(isoOf({ day: "29", month: "2", year: "2027" })).toBe("");
});
