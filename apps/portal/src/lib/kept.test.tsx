import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { createBrowserRouter, Link, Outlet, RouterProvider } from "react-router";
import { afterEach, beforeEach, expect, test } from "vitest";

import { ConfirmProvider } from "../components/Confirm";
import { stepsBackTo, useKept, useKeptPage, useKeptText, useTrail } from "./kept";
import { LeaveGuard, useUnsavedChanges } from "./useUnsavedChanges";

function Root() {
  useTrail();
  return (
    <>
      <LeaveGuard />
      <Outlet />
    </>
  );
}

function List() {
  const [q, setQ] = useKeptText();
  const [show, setShow] = useKept("show", "active", ["active", "all"]);
  const [page, setPage] = useKeptPage();
  return (
    <>
      <input aria-label="بحث" value={q} onChange={(e) => setQ(e.target.value)} />
      <button
        type="button"
        onClick={() => {
          setShow("all");
          setPage(3);
        }}
      >
        الكل
      </button>
      <p>{`${show} ${page}`}</p>
      <Link to="/list">القائمة</Link>
      <Link to="/record">السجل</Link>
    </>
  );
}

function Record() {
  const note = useUnsavedChanges();
  const other = useUnsavedChanges(false);
  return (
    <div onInput={note.onInput}>
      <textarea aria-label="ملاحظة" />
      <button type="button" onClick={note.saved}>
        حفظ
      </button>
      <Link to="/list">خروج</Link>
      <p>{other.dirty ? "x" : `خطوات ${stepsBackTo("/list")}`}</p>
    </div>
  );
}

const settle = () => act(() => new Promise((done) => setTimeout(done, 20)));

beforeEach(async () => {
  window.history.replaceState(null, "", "/list");
  const router = createBrowserRouter([
    {
      element: <Root />,
      children: [
        { path: "/list", element: <List /> },
        { path: "/record", element: <Record /> },
      ],
    },
  ]);
  render(
    <ConfirmProvider>
      <RouterProvider router={router} />
    </ConfirmProvider>,
  );
  await settle();
});
afterEach(cleanup);

const click = async (name: string, role = "link") => {
  fireEvent.click(screen.getByRole(role, { name }));
  await settle();
};

test("a list is found again as it was left; a link to it starts afresh", async () => {
  fireEvent.change(screen.getByLabelText("بحث"), { target: { value: "أحمد" } });
  await settle();
  await click("الكل", "button");
  // Two changes in one go are both kept, and the typed name stays out of the address.
  expect(window.location.search).toBe("?show=all&page=3");
  await click("السجل");
  expect(screen.getByText("خطوات 1")).toBeTruthy();
  act(() => window.history.back());
  await settle();
  expect((screen.getByLabelText("بحث") as HTMLInputElement).value).toBe("أحمد");
  expect(screen.getByText("all 3")).toBeTruthy();
  await click("القائمة");
  expect((screen.getByLabelText("بحث") as HTMLInputElement).value).toBe("");
  expect(screen.getByText("active 1")).toBeTruthy();
});

test("leaving unsaved work asks first, and not once it is saved", async () => {
  await click("السجل");
  fireEvent.input(screen.getByLabelText("ملاحظة"), { target: { value: "نص" } });
  await click("خروج");
  expect(screen.getByText("مغادرة دون حفظ؟")).toBeTruthy();
  await click("البقاء", "button");
  expect(window.location.pathname).toBe("/record");
  await click("حفظ", "button");
  await click("خروج");
  expect(window.location.pathname).toBe("/list");
});
