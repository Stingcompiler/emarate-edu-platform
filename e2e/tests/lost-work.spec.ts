import { expect, test, type Page } from "@playwright/test";

import { signIn } from "./helpers";

/**
 * What a person typed, searched for or is told (UX audit 2026-12-23): unsaved work is never
 * lost without a question, a list is found again as it was left, and a page never says
 * «nothing here» when the server failed.
 */
const staff = (role: string) => `${role}@demo.ecst.test`;

async function asksBeforeLeaving(page: Page, path: string, field: string) {
  if (path) await page.goto(path);
  const box = page.locator(field).filter({ visible: true }).first();
  await box.fill("نص للتجربة");
  await page.locator("nav a[href^='/']").filter({ visible: true }).first().click();
  const ask = page.getByRole("alertdialog");
  await expect(ask, path).toContainText("مغادرة دون حفظ؟");
  await ask.getByRole("button", { name: "البقاء" }).click();
  await expect(box, path).toHaveValue("نص للتجربة");
  // On to the next form: leaving it for real.
  await page.locator("nav a[href^='/']").filter({ visible: true }).first().click();
  await ask.getByRole("button", { name: "مغادرة وتجاهل التعديلات" }).click();
  await expect(ask).toHaveCount(0);
}

test.use({ actionTimeout: 15_000 });

test("the forms of the staff ask before losing what was typed", async ({ page }) => {
  test.setTimeout(120_000);
  await signIn(page, staff("admin"));
  await asksBeforeLeaving(page, "/notifications/new", "main textarea");
  await asksBeforeLeaving(page, "/system/users", "main input[placeholder^='مثال: أحمد']");
  await asksBeforeLeaving(page, "/students/new", "main form input");
  await asksBeforeLeaving(page, "/settings", "main input[placeholder='LinkedIn']");
});

test("student affairs and HR forms ask before losing what was typed", async ({ page }) => {
  await signIn(page, staff("student.affairs"));
  await asksBeforeLeaving(page, "/cases/new", "main textarea");
  await asksBeforeLeaving(page, "/regulations/new", "main textarea");
  await page.context().clearCookies();
  await signIn(page, staff("hr"));
  await asksBeforeLeaving(page, "/hr/notices/new", "main textarea");
});

test("a grading note is kept until it is saved or dropped", async ({ page }) => {
  await signIn(page, staff("teacher"));
  await asksBeforeLeaving(page, "/live/new", "main input[dir='ltr']");
  await page.goto("/grading");
  await page.locator("main a[href^='/submissions/']").first().click();
  await asksBeforeLeaving(page, "", "main textarea");
});

test("a student's written answer waits on the device", async ({ page }) => {
  await signIn(page, "26-IT-0001");
  await page.goto("/tasks");
  await page.locator("main a[href^='/assignments/']").filter({ visible: true }).first().click();
  const answer = page.locator("main textarea");
  await answer.fill("إجابتي قبل التسليم");
  await expect(page.getByText("محفوظ على هذا الجهاز")).toBeVisible();
  await page.reload();
  await expect(answer).toHaveValue("إجابتي قبل التسليم");
  await answer.fill("");
});

test("a list is found again as it was left", async ({ page }) => {
  await signIn(page, staff("head.registrar"));
  await page.goto("/students");
  const search = page.getByLabel("بحث بالاسم أو رقم النظام");
  await search.fill("سارة");
  await page.getByRole("button", { name: "المستوى 1", exact: true }).click();
  await expect(page).toHaveURL(/\?level=1$/); // the name typed is not in the address
  const record = page
    .locator("main a[href^='/students/']")
    .filter({ visible: true, hasText: "سارة" });
  await record.first().click();
  await expect(page).toHaveURL(/\/students\/[0-9a-f-]{36}$/);
  // The page's own way back, then the browser's.
  // (The sidebar has the same name: that one opens a fresh list.)
  await page
    .locator("header, main")
    .getByRole("link", { name: "سجل الطلاب" })
    .filter({ visible: true })
    .first()
    .click();
  await expect(page).toHaveURL(/\/students\?level=1$/);
  await expect(search).toHaveValue("سارة");
  await record.first().click();
  await expect(page).toHaveURL(/\/students\/[0-9a-f-]{36}$/);
  await page.goBack();
  await expect(search).toHaveValue("سارة");
});

test("a failed list says so instead of «nothing here»", async ({ page }) => {
  await signIn(page, "26-IT-0001");
  await page.route(/\/api\/v1\/(me\/courses|assignments|lectures|exams)/, (route) =>
    route.fulfill({ status: 503, json: { detail: "down" } }),
  );
  await page.goto("/courses");
  await expect(page.locator("main").getByText("تعذّر تحميل هذا القسم.")).toBeVisible();
  await expect(page.getByText("لا مواد هذا الفصل")).toHaveCount(0);
  await page.unrouteAll();
  await page.locator("main").getByRole("button", { name: "إعادة المحاولة" }).click();
  await expect(page.locator("main a[href^='/courses/']").first()).toBeVisible();
});
