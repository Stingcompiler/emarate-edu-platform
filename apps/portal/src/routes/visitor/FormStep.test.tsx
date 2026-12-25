import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { ConnectivityBar } from "../../components/ConnectivityBar";
import { ConfirmProvider } from "../../components/Confirm";

const patch = vi.fn();
vi.mock("../../lib/visitor", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../../lib/visitor")>()),
  visitorApi: { PATCH: (...a: unknown[]) => patch(...a), POST: vi.fn(), GET: vi.fn() },
}));

import { ADMISSION_PRESET } from "../../lib/admissionPreset";
import { FormStep } from "./Apply";

const app = {
  public_id: "app-1",
  reference_no: "APP-1",
  program_name: "بكالوريوس تقنية المعلومات",
  full_name: "سلمى",
  email: "s@example.com",
  phone_e164: "",
  answers: {},
  status: "draft",
  form: null,
  required_documents: [],
  documents: [],
  submitted_at: null,
};

function setOnline(value: boolean) {
  Object.defineProperty(navigator, "onLine", { configurable: true, get: () => value });
  window.dispatchEvent(new Event(value ? "online" : "offline"));
}

function show(over: Record<string, unknown> = {}, problems?: Record<string, string>) {
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <ConfirmProvider>
          <ConnectivityBar />
          <FormStep
            app={{ ...app, ...over } as never}
            problems={problems}
            onNext={vi.fn()}
            onChangeProgram={vi.fn()}
          />
        </ConfirmProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  localStorage.clear();
  patch.mockReset();
  setOnline(true);
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

it("offline: the strip says what is safe, the draft is kept on the device, nothing blocks; online: it goes to the server (design review B1)", async () => {
  patch.mockResolvedValue({ data: { ok: true } });
  show();
  setOnline(false);
  // The strip appears; no dialog, and the status is still a quiet line.
  await waitFor(() => expect(screen.getByText(/جهازك غير متصل الآن/)).toBeTruthy());
  expect(screen.queryByRole("alertdialog")).toBeNull();

  fireEvent.change(screen.getByLabelText("الهاتف"), { target: { value: "+249912345678" } });
  // 1. The local badge (dashed, «pending»): kept on the device, waiting to be sent.
  await waitFor(() => expect(screen.getByText("محفوظة على الجهاز · بانتظار الإرسال")).toBeTruthy());
  expect(JSON.parse(localStorage.getItem("app:app-1")!)).toMatchObject({
    pending: true,
    value: { phone: "+249912345678" },
  });
  expect(patch).not.toHaveBeenCalled();
  // What needs the server says so, under the button.
  expect(
    (screen.getByRole("button", { name: "التالي: المستندات" }) as HTMLButtonElement).disabled,
  ).toBe(true);
  expect(screen.getByText(/يحتاج اتصالًا بالإنترنت/)).toBeTruthy();

  // 2. The connection returns: it is sent (the page waits a moment after the last keystroke).
  setOnline(true);
  await waitFor(() => expect(patch).toHaveBeenCalledTimes(1), { timeout: 4000 });
  // 3. The server badge replaces the local one, and the strip is gone.
  await waitFor(() => expect(screen.getByText(/محفوظة على الخادم/)).toBeTruthy());
  expect(screen.queryByText("محفوظة على الجهاز · بانتظار الإرسال")).toBeNull();
  expect(screen.queryByText(/جهازك غير متصل الآن/)).toBeNull();
  expect(JSON.parse(localStorage.getItem("app:app-1")!).pending).toBe(false);
});

it("a draft kept on the device survives a reload", () => {
  localStorage.setItem(
    "app:app-1",
    JSON.stringify({
      value: { fullName: "سلمى عثمان", phone: "+249", answers: {} },
      at: Date.now(),
      pending: true,
    }),
  );
  show();
  expect((screen.getByLabelText("الاسم الكامل *") as HTMLInputElement).value).toBe("سلمى عثمان");
  expect(screen.getByText("محفوظة على الجهاز · بانتظار الإرسال")).toBeTruthy();
});

const college = {
  title: "استمارة طلب الالتحاق بالكلية",
  intro: "املأ الاستمارة بدقة.",
  steps: [
    {
      sections: [
        {
          title: "بيانات الطلب",
          fields: [
            {
              key: "application_path",
              type: "select",
              label: "مسار التقديم",
              required: true,
              options: ["قبول جديد", "تجسير"],
              help: "اختر «تجسير» إن كنت تحمل دبلومًا.",
            },
            {
              key: "previous_university",
              type: "text",
              label: "اسم الجامعة السابقة",
              required: true,
              show_if: { key: "application_path", in: ["تجسير"] },
            },
            {
              key: "full_name_ar",
              type: "text",
              label: "الاسم الكامل باللغة العربية",
              required: true,
            },
            { key: "student_phone", type: "phone", label: "رقم هاتف الطالب", required: true },
          ],
        },
      ],
    },
  ],
};

it("the college's form: sections, bold labels tied to inputs, «تعليمات», conditions and the server's errors beside the fields (owner, 2026-11-01)", () => {
  show({ form: { schema: college }, academic_year: "2026/2027" }, { full_name_ar: "Required." });
  expect(screen.getByRole("heading", { name: "استمارة طلب الالتحاق بالكلية" })).toBeTruthy();
  expect(screen.getByText("2026/2027")).toBeTruthy();
  expect(screen.getAllByRole("heading", { name: "بيانات الطلب" }).length).toBe(2); // form + guide
  // The form asks for the name and phone itself: the built-in two are not asked twice.
  expect(screen.queryByLabelText("الاسم الكامل *")).toBeNull();
  expect(screen.queryByLabelText("الهاتف")).toBeNull();
  // The error sits under its field, in Arabic, and is announced with it.
  const name = screen.getByLabelText(/الاسم الكامل باللغة العربية/);
  expect(name.getAttribute("aria-invalid")).toBe("true");
  expect(screen.getByText("هذا الحقل مطلوب.")).toBeTruthy();
  // «تعليمات» opens the registrar's explanation.
  const help = screen.getByRole("button", { name: /تعليمات.*مسار التقديم/ });
  expect(help.getAttribute("aria-expanded")).toBe("false");
  fireEvent.click(help);
  expect(help.getAttribute("aria-expanded")).toBe("true");
  expect(screen.getAllByText("اختر «تجسير» إن كنت تحمل دبلومًا.").length).toBeGreaterThan(0);
  // A conditional field appears only for its answer.
  expect(screen.queryByLabelText(/اسم الجامعة السابقة/)).toBeNull();
  fireEvent.click(screen.getByLabelText(/مسار التقديم/));
  fireEvent.click(screen.getByRole("option", { name: "تجسير" }));
  expect(screen.getByLabelText(/اسم الجامعة السابقة/)).toBeTruthy();
  // The guide lists the same explanation and says when the conditional field applies.
  expect(screen.getByText("دليل تعبئة الاستمارة")).toBeTruthy();
  expect(screen.getByText(/^يظهر عند اختيار «تجسير» في «مسار التقديم»/)).toBeTruthy();
});

it("the ready-made form takes a passport, and a wrong shape is said on leaving the field (review 2026-12-24)", async () => {
  patch.mockResolvedValue({ data: { ok: true } });
  show({ form: { schema: ADMISSION_PRESET } });
  // Which number is asked follows the document chosen.
  expect(screen.queryByLabelText(/^الرقم الوطني/)).toBeNull();
  fireEvent.click(screen.getByLabelText(/^نوع الهوية/));
  fireEvent.click(screen.getByRole("option", { name: "جواز السفر" }));
  expect(screen.queryByLabelText(/^الرقم الوطني/)).toBeNull();
  const passport = screen.getByLabelText(/^رقم جواز السفر/) as HTMLInputElement;

  // While first typing: nothing; on leaving: the problem; once right: gone.
  fireEvent.change(passport, { target: { value: "P 1" } });
  expect(passport.getAttribute("aria-invalid")).toBeNull();
  fireEvent.blur(passport);
  expect(passport.getAttribute("aria-invalid")).toBe("true");
  expect(screen.getByText(/^الصيغة غير صحيحة/)).toBeTruthy();
  // An Arabic keyboard's digits are read as 0–9.
  fireEvent.change(passport, { target: { value: "P٠١٢٣٤٥٦٧" } });
  expect(passport.value).toBe("P01234567");
  expect(passport.getAttribute("aria-invalid")).toBeNull();

  // A wrong phone never left still stops the way to the documents, and never the draft.
  fireEvent.change(screen.getByLabelText(/^الاسم الكامل باللغة العربية/), {
    target: { value: "سلمى عثمان" },
  });
  const phone = screen.getByLabelText(/^رقم هاتف الطالب/);
  fireEvent.change(phone, { target: { value: "0501234567" } });
  patch.mockClear();
  fireEvent.click(screen.getByRole("button", { name: "التالي: المستندات" }));
  expect(phone.getAttribute("aria-invalid")).toBe("true");
  expect(screen.getByText(/^رقم الهاتف غير صحيح/)).toBeTruthy();
  expect(patch).not.toHaveBeenCalled();
  await waitFor(() => expect(patch).toHaveBeenCalledTimes(1), { timeout: 4000 });
  expect(patch.mock.calls[0]![1].body).not.toHaveProperty("phone_e164");
  fireEvent.change(phone, { target: { value: "+971501234567" } });
  patch.mockClear();
  fireEvent.click(screen.getByRole("button", { name: "التالي: المستندات" }));
  await waitFor(() => expect(patch).toHaveBeenCalled());
  expect(patch.mock.calls[0]![1].body.phone_e164).toBe("+971501234567");
});
