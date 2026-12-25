import { type Page, expect, test } from "@playwright/test";

import { ADMISSION_PRESET } from "../../apps/portal/src/lib/admissionPreset";
import { choose, lastCode, offscreen, signIn } from "./helpers";

// Review 2026-12-24: people outside Sudan. A device in Dubai is two hours ahead of the college.
// Mocked replies must reach the page: no service worker in between.
test.use({ timezoneId: "Asia/Dubai", serviceWorkers: "block" });

// The server never sends the applicant the college's own fields.
const APPLICANT_FORM = {
  ...ADMISSION_PRESET,
  steps: ADMISSION_PRESET.steps!.map((step) => ({
    ...step,
    sections: step.sections!.map((s) => ({
      ...s,
      fields: s.fields!.filter((f) => !f.audience || f.audience === "applicant"),
    })),
  })),
};

const SHOTS = process.env.E2E_SHOTS;
async function fits(page: Page, name: string, project: string) {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${project}-${name}.png`, fullPage: true });
  expect(await offscreen(page), name).toEqual([]);
}

test("an applicant with a passport hears of a wrong number while filling the form", async ({
  page,
}, info) => {
  const email = `abroad-${info.project.name}-${Date.now()}@example.test`;
  // The demo's form is a short one; this is the college's ready-made form.
  await page.route(/\/api\/visitor\/applications\/[0-9a-f-]+$/, async (route) => {
    if (route.request().method() !== "GET") return route.continue();
    const response = await route.fetch();
    const body = await response.json();
    await route.fulfill({ response, json: { ...body, form: { schema: APPLICANT_FORM } } });
  });
  await page.goto("/apply?program=BIT");
  await page.getByLabel("البريد الإلكتروني").fill(email);
  await page.getByRole("button", { name: "إرسال رمز التحقق" }).click();
  await page.getByLabel("رمز التحقق").fill(await lastCode(email));
  await page.getByRole("button", { name: "متابعة", exact: true }).click();
  await page.getByRole("button", { name: /البرنامج الذي اخترته من الموقع/ }).click();

  await page.getByLabel(/^الاسم الكامل باللغة العربية/).fill("Rahul كومار");
  // Every nationality, found by typing.
  await page.getByLabel(/^الجنسية/).click();
  await page.getByPlaceholder("ابحث").fill("هند");
  await page.getByRole("option", { name: "هندي", exact: true }).click();
  await expect(page.getByLabel(/^الرقم الوطني/)).toHaveCount(0);
  await choose(page.getByLabel(/^نوع الهوية/), "جواز السفر");
  const passport = page.getByLabel(/^رقم جواز السفر/);
  await passport.fill("K 12");
  await page.getByLabel(/^رقم هاتف الطالب/).fill("0501234567");
  await page.getByRole("button", { name: "التالي: المستندات" }).click();
  await expect(passport).toBeFocused();
  await expect(page.getByText(/^الصيغة غير صحيحة/)).toBeVisible();
  await expect(page.getByText(/^رقم الهاتف غير صحيح/)).toBeVisible();
  await fits(page, "form", info.project.name);
  await passport.fill("K1234567");
  await page.getByLabel(/^رقم هاتف الطالب/).fill("+971501234567");
  await page.getByRole("button", { name: "التالي: المستندات" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "المستندات" })).toBeVisible();
});

test("a student abroad reads the college's hour and their own", async ({ page }, info) => {
  await signIn(page, "26-IT-0001");
  for (const path of ["/", "/tasks", "/exams"]) {
    await page.goto(path);
    await expect(page.getByText(/المواعيد بتوقيت الخرطوم \(الآن/)).toBeVisible();
    await page.waitForLoadState("networkidle");
    await fits(page, path === "/" ? "home" : path.slice(1), info.project.name);
  }
  await expect(
    page
      .getByText(/بتوقيتك/)
      .locator("visible=true")
      .first(),
  ).toBeVisible();
});

test("a teacher abroad writes the exam's hour as the college reads it", async ({ page }, info) => {
  await signIn(page, "teacher@demo.ecst.test");
  await page.goto("/exams/new");
  await page.getByLabel("المادة").click();
  await page.getByRole("option").nth(1).click();
  const opens = page.getByLabel("يفتح (بتوقيت الخرطوم)");
  await opens.fill("2027-03-01T10:00");
  await page.getByLabel("يُغلق (بتوقيت الخرطوم)").fill("2027-03-01T12:00");
  await page.getByLabel("اسم الاختبار").fill(`خارج السودان ${info.project.name}`);
  await fits(page, "exam-new", info.project.name);
  const sent = page.waitForResponse(
    (r) => r.url().endsWith("/api/v1/exams") && r.request().method() === "POST",
  );
  await page
    .getByRole("button", { name: /حفظ|التالي|إنشاء/ })
    .first()
    .click();
  // 10:00 in Khartoum (UTC+2), whatever the device says.
  const exam = await (await sent).json();
  expect(new Date(exam.opens_at).toISOString()).toBe("2027-03-01T08:00:00.000Z");
});

test("the admin sees the mail that did not arrive and sends it again", async ({ page }, info) => {
  let left = 2;
  const latest = [
    {
      id: 2,
      to: "a.very.long.address.of.a.student@students.example.test",
      error: "SMTPServerDisconnected: Connection unexpectedly closed",
      created_at: new Date().toISOString(),
    },
    {
      id: 1,
      to: "salma@example.test",
      error: "550 5.1.1 User unknown",
      created_at: new Date(Date.now() - 7_200_000).toISOString(),
    },
  ];
  await page.route("**/api/v1/failed-emails", async (route) => {
    if (route.request().method() === "POST") {
      left = 0;
      return route.fulfill({ json: { resent: 2, dropped: 0 } });
    }
    await route.fulfill({
      json: {
        count: left,
        latest: left ? latest : [],
        late: left,
        late_since: left ? latest[1]!.created_at : null,
      },
    });
  });
  await page.route("**/api/v1/system-status", async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    await route.fulfill({
      response,
      json: { ...body, email: { ...body.email, failed: left, late: left } },
    });
  });
  await signIn(page, "admin@demo.ecst.test");
  await page.goto("/system");
  await expect(page.getByText("البريد متوقف: رسائل تنتظر")).toBeVisible();
  await fits(page, "home-admin", info.project.name);
  await page.getByRole("link", { name: /رسائل بريد لم تصل/ }).click();
  await expect(page.getByText("البريد متوقف، وتنتظر: رسالتان")).toBeVisible();
  await expect(page.getByText("لم تصل إلى أصحابها: رسالتان")).toBeInViewport();
  await fits(page, "mail", info.project.name);
  await page.getByRole("button", { name: "أعد الإرسال" }).click();
  await expect(page.getByText(/^لا رسائل متعثرة/)).toBeVisible();
});

test("the admin sees that the background service is stopped", async ({ page }, info) => {
  await page.route("**/api/v1/system-status", async (route) => {
    const response = await route.fetch();
    const worker = { ok: false, last_seen: new Date(Date.now() - 7_200_000).toISOString() };
    await route.fulfill({ response, json: { ...(await response.json()), worker } });
  });
  await signIn(page, "admin@demo.ecst.test");
  await page.goto("/system");
  await page.getByRole("link", { name: /الخدمة الخلفية متوقفة/ }).click();
  await expect(page.getByText(/آخر إشارة منها/)).toBeInViewport();
  await fits(page, "worker", info.project.name);
  await page.unrouteAll({ behavior: "ignoreErrors" }); // the page asks again on its own
});

test("the log is exported whole, not the page on screen", async ({ page }, info) => {
  await signIn(page, "admin@demo.ecst.test");
  await page.goto("/department/audit");
  const button = page.getByRole("button", { name: /^تصدير الكل CSV \(/ });
  const total = Number((await button.textContent())!.match(/\d[\d,٬]*/)![0].replace(/\D/g, ""));
  await fits(page, "audit", info.project.name);
  const download = page.waitForEvent("download");
  await button.click();
  const { readFile } = await import("node:fs/promises");
  const text = await readFile((await (await download).path())!, "utf8");
  const entries = text.match(/^\uFEFF?\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,/gm)!.length;
  // Other tests write to the log meanwhile: never fewer than the page said.
  expect(entries).toBeGreaterThanOrEqual(total);
  expect(total).toBeGreaterThan(10);
});
