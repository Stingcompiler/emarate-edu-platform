import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, expect, it } from "vitest";

import { DateField, clockOf, isoOf, partsOf } from "./DateField";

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

it("reads and writes the hour as 1–12 with morning or evening", () => {
  for (const [clock, hour, half] of [
    ["00:05", "12", "am"],
    ["09:30", "9", "am"],
    ["12:00", "12", "pm"],
    ["23:59", "11", "pm"],
  ]) {
    const parts = partsOf(`2027-03-01T${clock}`, "datetime");
    expect([parts.hour, parts.half]).toEqual([hour, half]);
    expect(clockOf(parts)).toBe(clock);
  }
  expect(clockOf({ hour: "10", minute: "75", half: "am" })).toBe("");
});

it("takes a 24-hour clock, and says when a date with its hour is only half filled", () => {
  const got: [string, boolean][] = [];
  render(
    <DateField
      kind="datetime"
      label="يفتح"
      value=""
      onChange={(v, whole) => got.push([v, whole])}
    />,
  );
  type("اليوم", "5");
  expect(got.at(-1)).toEqual(["", false]);
  fireEvent.blur(screen.getByRole("textbox", { name: "اليوم" }));
  expect(screen.getByText(/أكمل التاريخ والساعة/)).toBeTruthy();
  type("اليوم", "");
  expect(got.at(-1)).toEqual(["", true]);
  type("الساعة", "14");
  expect((screen.getByRole("textbox", { name: "الساعة" }) as HTMLInputElement).value).toBe("2");
  expect(screen.getByRole("combobox", { name: "صباحًا أو مساءً" }).textContent).toContain("مساءً");
});
