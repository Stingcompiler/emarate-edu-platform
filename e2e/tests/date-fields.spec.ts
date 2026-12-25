import { type Page, expect, test } from "@playwright/test";

import { choose, fillDate, offscreen, signIn } from "./helpers";

/** Every date and hour of the portal is day, month by name, year and an hour with ص/م, whatever
 * the browser's language (owner, 2026-12-25). */
const look = async (page: Page, project: string, name: string) => {
  await expect(
    page.locator('input[type="date"], input[type="datetime-local"], input[type="time"]'),
  ).toHaveCount(0);
  expect(await offscreen(page)).toEqual([]);
  if (!process.env.E2E_SHOTS) return;
  await page.waitForTimeout(400);
  const path = `${process.env.E2E_SHOTS}/${project}-date-${name}.png`;
  await page.screenshot({ path, fullPage: true });
};

test("the teacher's forms take a whole date, or say what is left of it", async ({ page }, info) => {
  await signIn(page, "teacher@demo.ecst.test");
  await page.goto("/assignments/new");
  await choose(page.getByRole("combobox", { name: "المادة" }), /IT101/);
  await page.getByLabel("العنوان", { exact: true }).fill("واجب");
  await fillDate(page, "آخر موعد", "2027-03-01T23:59");
  const publish = page.getByRole("button", { name: "نشر للطلاب" });
  await expect(publish).toBeEnabled();
  // Half an opening time is not «no opening time».
  const opens = page.getByRole("group", { name: "يفتح (اختياري)" });
  await opens.getByLabel("اليوم").fill("20");
  await expect(publish).toBeDisabled();
  await expect(page.getByText("أكمل موعد الفتح أو امسحه")).toBeVisible();
  await page.getByRole("button", { name: "بخصم" }).click();
  await look(page, info.project.name, "assignment");
  await opens.getByLabel("اليوم").fill("");
  await expect(page.getByText("أكمل آخر موعد للمتأخر")).toBeVisible();

  await page.goto("/live/new");
  await expect(
    page.getByRole("group", { name: "من", exact: true }).getByLabel("الساعة"),
  ).toHaveValue("10");
  await look(page, info.project.name, "live");

  await page.goto("/exams/new");
  const closes = page.getByRole("group", { name: /^يُغلق/ });
  await closes.getByLabel("السنة").fill("20");
  await expect(page.getByRole("button", { name: /التالي/ })).toBeDisabled();
  await look(page, info.project.name, "exam");
});

test("an admission cycle opens and closes on whole dates", async ({ page }, info) => {
  await signIn(page, "head.registrar@demo.ecst.test");
  await page.goto("/admissions/cycles");
  await page.getByText("دورة جديدة").click();
  await fillDate(page, "يفتح", "2027-03-01");
  await look(page, info.project.name, "cycles");
  await page.getByRole("button", { name: "تعديل", exact: true }).first().click();
  await expect(page.getByRole("group", { name: "يُغلق", exact: true })).toHaveCount(2);
  await look(page, info.project.name, "cycle-edit");
});

test("a regulation's date is optional, never half", async ({ page }, info) => {
  await signIn(page, "student.affairs@demo.ecst.test");
  await page.goto("/regulations/new");
  await page.getByLabel("العنوان", { exact: true }).fill("لائحة");
  const draft = page.getByRole("button", { name: "حفظ مسودة" });
  await expect(draft).toBeEnabled();
  await page.getByRole("group", { name: "تاريخ السريان" }).getByLabel("السنة").fill("2027");
  await expect(draft).toBeDisabled();
  await look(page, info.project.name, "regulation");
});

test("an event's preview stands a date being retyped", async ({ page }, info) => {
  await signIn(page, "site@demo.ecst.test");
  await page.goto("/events/new");
  const starts = page.getByRole("group", { name: /^يبدأ/ });
  await starts.getByLabel("السنة").fill("202");
  await expect(page.getByText(/موعدا البداية والنهاية/)).toBeVisible();
  await look(page, info.project.name, "event");
});
