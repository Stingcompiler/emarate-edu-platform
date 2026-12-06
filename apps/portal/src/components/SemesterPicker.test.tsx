import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { placeOf, SemesterPicker } from "./SemesterPicker";

afterEach(cleanup);

describe("SemesterPicker (owner, 2026-12-06 and 2026-12-07)", () => {
  it("names the level and the plan's semester, nothing more", () => {
    expect(placeOf(1)).toBe("المستوى الأول — الفصل 1");
    expect(placeOf(3)).toBe("المستوى الثاني — الفصل 3");
    expect(placeOf(4)).toBe("المستوى الثاني — الفصل 4");
    expect(placeOf(10)).toBe("المستوى الخامس — الفصل 10");
  });

  it("lists two semesters under each level of the programme, every one open", () => {
    const onChange = vi.fn();
    render(<SemesterPicker levels={4} value={null} onChange={onChange} />);
    const radios = screen.getAllByRole("radio") as HTMLButtonElement[];
    expect(radios.map((r) => r.textContent)).toEqual(
      [1, 2, 3, 4, 5, 6, 7, 8].map((n) => `الفصل ${n}`),
    );
    expect(radios.some((r) => r.disabled)).toBe(false);
    fireEvent.click(radios[1]!);
    expect(onChange).toHaveBeenCalledWith(2);
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("says the level at once when a semester is picked", () => {
    render(<SemesterPicker levels={5} value={3} onChange={() => {}} />);
    expect(screen.getAllByRole("radio")).toHaveLength(10);
    expect(screen.getByRole("status").textContent).toBe("المستوى الثاني — الفصل 3");
  });
});
