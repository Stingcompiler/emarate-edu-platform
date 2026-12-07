import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("../lib/auth", () => ({ useMe: () => ({ data: { email: "admin@college.test" } }) }));

import { OwnPasswordField } from "./OwnPassword";

afterEach(cleanup);

function Form() {
  const [password, setPassword] = useState("");
  return <OwnPasswordField value={password} onChange={setPassword} />;
}

describe("OwnPasswordField", () => {
  it("names the account whose password is asked, to the admin and to the browser", () => {
    // Production 2026-12-06: every deletion was refused as a wrong password while the admin
    // signed in at will; the browser kept another account's password for the site.
    const { container } = render(<Form />);
    expect(screen.getByText(/admin@college\.test/)).toBeTruthy();
    const username = container.querySelector<HTMLInputElement>('input[autocomplete="username"]');
    expect(username?.value).toBe("admin@college.test");
    expect(screen.getByLabelText(/كلمة مرورك في المنصة/).getAttribute("autocomplete")).toBe(
      "current-password",
    );
  });

  it("says when the hidden letters are Arabic, and only then", () => {
    render(<Form />);
    const field = screen.getByLabelText(/كلمة مرورك في المنصة/);
    fireEvent.change(field, { target: { value: "Secret-123" } });
    expect(screen.getByRole("status").textContent).toBe("");
    fireEvent.change(field, { target: { value: "سثؤقثف" } });
    expect(screen.getByRole("status").textContent).toContain("لوحة المفاتيح عربية");
  });
});
