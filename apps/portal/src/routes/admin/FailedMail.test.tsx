import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, expect, it, vi } from "vitest";

import { ConfirmProvider } from "../../components/Confirm";
import { ToastProvider } from "../../components/Toast";

const get = vi.fn();
const post = vi.fn();
vi.mock("../../lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../lib/api")>()),
  api: { GET: (...a: unknown[]) => get(...a), POST: (...a: unknown[]) => post(...a) },
}));

import { FailedMail } from "./FailedMail";

afterEach(cleanup);
const answer = (data: unknown) => ({ data, response: new Response(null, { status: 200 }) });

it("lists who did not get their mail and why, and sends it again (review 2026-12-24)", async () => {
  get.mockResolvedValueOnce(
    answer({
      late: 12,
      late_since: "2026-12-24T08:00:00Z",
      count: 3,
      latest: [{ id: 1, to: "a@x.test", error: "smtp down", created_at: "2026-12-24T08:00:00Z" }],
    }),
  );
  get.mockResolvedValue(answer({ count: 0, latest: [], late: 0, late_since: null }));
  post.mockResolvedValue(answer({ resent: 2, dropped: 1 }));
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <ToastProvider>
          <ConfirmProvider>
            <FailedMail />
          </ConfirmProvider>
        </ToastProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  expect(await screen.findByText("لم تصل إلى أصحابها: 3 رسائل")).toBeTruthy();
  expect(screen.getByText(/^البريد متوقف، وتنتظر: 12 رسالة/)).toBeTruthy(); // the worker is stopped
  expect(screen.getByText("a@x.test")).toBeTruthy();
  expect(screen.getByText("smtp down")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "أعد الإرسال" }));
  await waitFor(() => expect(post.mock.calls[0]![1]).toEqual({ body: { action: "resend" } }));
  expect(await screen.findByText(/^أُعيدت إلى الإرسال: رسالتان/)).toBeTruthy();
  expect(await screen.findByText(/^لا رسائل متعثرة/)).toBeTruthy();
  expect(screen.queryByText(/^البريد متوقف/)).toBeNull();
});
