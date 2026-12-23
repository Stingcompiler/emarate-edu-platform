import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";

import { WhenEmpty } from "./WhenEmpty";

afterEach(cleanup);
const read = (state: "success" | "error" | "loading") => ({
  isError: state === "error",
  isLoading: state === "loading",
  isPending: state === "loading",
});

test("«nothing here» is said only when every read answered", () => {
  const { rerender } = render(<WhenEmpty of={read("success")}>لا مواد</WhenEmpty>);
  expect(screen.getByText("لا مواد")).toBeTruthy();
  rerender(<WhenEmpty of={[read("success"), read("error")]}>لا مواد</WhenEmpty>);
  expect(screen.queryByText("لا مواد")).toBeNull();
  expect(screen.getByRole("alert").textContent).toContain("تعذّر تحميل");
  expect(screen.getByRole("button", { name: "إعادة المحاولة" })).toBeTruthy();
  rerender(<WhenEmpty of={read("loading")}>لا مواد</WhenEmpty>);
  expect(screen.queryByText("لا مواد")).toBeNull();
  expect(screen.getByRole("status")).toBeTruthy();
});
