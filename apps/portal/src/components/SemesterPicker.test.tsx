import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { placeOf, SemesterPicker } from "./SemesterPicker";

afterEach(cleanup);

describe("SemesterPicker (owner, 2026-12-06)", () => {
  it("names the level a semester of the plan belongs to", () => {
    expect(placeOf(1)).toBe("المستوى الأول — الفصل الدراسي الأول");
    expect(placeOf(3)).toBe("المستوى الثاني — الفصل الدراسي الأول");
    expect(placeOf(10)).toBe("المستوى الخامس — الفصل الدراسي الثاني");
  });

  it("lists two semesters under each level of the programme and closes the untaught ones", () => {
    const onChange = vi.fn();
    render(<SemesterPicker levels={4} open={[1, 3, 5, 7]} value={null} onChange={onChange} />);
    const radios = screen.getAllByRole("radio") as HTMLButtonElement[];
    expect(radios).toHaveLength(8);
    expect(radios.filter((r) => r.disabled).map((r) => r.textContent)).toEqual([
      "الفصل 2",
      "الفصل 4",
      "الفصل 6",
      "الفصل 8",
    ]);
    fireEvent.click(radios[1]!);
    expect(onChange).not.toHaveBeenCalled();
    fireEvent.click(radios[2]!);
    expect(onChange).toHaveBeenCalledWith(3);
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("says the level at once when a semester is picked", () => {
    render(<SemesterPicker levels={5} open={null} value={3} onChange={() => {}} />);
    expect(screen.getAllByRole("radio")).toHaveLength(10);
    expect(screen.getByRole("status").textContent).toBe(
      "أنت في المستوى الثاني — الفصل الدراسي الأول (الفصل 3 من برنامجك).",
    );
  });
});
