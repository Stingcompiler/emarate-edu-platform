import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { createPortal } from "react-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { FormDialog } from "./FormDialog";

afterEach(cleanup);

describe("FormDialog", () => {
  it("keeps its submit from a form it is shown from (review 2026-12-07)", () => {
    // «حذف القسم وكل ما فيه» is shown from the department's editor, itself a form: React sends
    // the dialog's submit up the component tree, portal or not, and the editor saved and closed.
    const outer = vi.fn();
    const inner = vi.fn();
    render(
      <form onSubmit={outer}>
        {createPortal(
          <FormDialog title="حذف القسم" submit="احذف نهائيًا" onSubmit={inner} onClose={() => {}}>
            <p>…</p>
          </FormDialog>,
          document.body,
        )}
      </form>,
    );
    fireEvent.submit(screen.getByRole("dialog"));
    expect(inner).toHaveBeenCalledTimes(1);
    expect(outer).not.toHaveBeenCalled();
  });

  it("shows one button when nothing is left to cancel", () => {
    render(
      <FormDialog title="حُذف" submit="إغلاق" cancel={false} onSubmit={() => {}} onClose={() => {}}>
        <p>…</p>
      </FormDialog>,
    );
    expect(screen.getAllByRole("button").map((b) => b.textContent)).toEqual(["إغلاق"]);
  });
});
