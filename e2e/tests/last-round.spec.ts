import { expect, test } from "@playwright/test";

import { choose, lastCode, offscreen, signIn } from "./helpers";

const SHOTS = process.env.E2E_SHOTS;

// Review round of 2026-12-25, its last part.
test("the browser's back goes one step back in the application", async ({ page }, info) => {
  const email = `back-${info.project.name}-${Date.now()}@example.test`;
  await page.goto("/apply?program=BIT");
  await page.getByLabel("البريد الإلكتروني").fill(email);
  await page.getByRole("button", { name: "إرسال رمز التحقق" }).click();
  await page.getByLabel("رمز التحقق").fill(await lastCode(email));
  await page.getByLabel(/الاسم الكامل/).fill("منى أحمد");
  await page.getByRole("button", { name: "متابعة", exact: true }).click();
  await page.getByRole("button", { name: /البرنامج الذي اخترته من الموقع/ }).click();
  await page.getByLabel("الهاتف").fill("+249912345678");
  await page.getByRole("button", { name: "التالي: المستندات" }).click();
  const title = (name: string) => page.getByRole("heading", { level: 1, name });
  await expect(title("المستندات")).toBeVisible();
  await page.goBack();
  await expect(title("المؤهل والبيانات")).toBeVisible();
  await expect(page.getByLabel("الهاتف")).toHaveValue("+249912345678");
  await page.goForward();
  await expect(title("المستندات")).toBeVisible();
  await page.goBack();
  await page.goBack();
  await expect(title("اختيار البرنامج")).toBeVisible();
});

test("the head registrar takes a student off a course and enrols them again", async ({
  page,
}, info) => {
  await signIn(page, "head.registrar@demo.ecst.test");
  await page.goto("/students");
  await page.getByLabel("بحث بالاسم أو رقم النظام").fill("26-IT-0001");
  await page
    .getByRole("link", { name: /محمد الطيب/ })
    .locator("visible=true")
    .first()
    .click();
  await page.getByRole("button", { name: "سحب من مهارات الحاسوب" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "سحب من المادة" }).click();
  await expect(page.getByText("سُحب الطالب من المادة")).toBeVisible();
  await page.getByRole("button", { name: "تسجيل في مادة" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("button", { name: "تسجيل", exact: true }).click();
  await expect(dialog.getByText("اختر المادة.")).toBeVisible();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${info.project.name}-enrol.png` });
  await choose(dialog.getByRole("combobox"), /مهارات الحاسوب/);
  await dialog.getByRole("button", { name: "تسجيل", exact: true }).click();
  await expect(page.getByText("سُجّل الطالب في المادة")).toBeVisible();
  await expect(page.getByRole("button", { name: "سحب من مهارات الحاسوب" })).toBeVisible();
  if (SHOTS)
    await page.screenshot({ path: `${SHOTS}/${info.project.name}-student.png`, fullPage: true });
  expect(await offscreen(page)).toEqual([]);
});

test("a refused department says why beside its button", async ({ page }, info) => {
  await signIn(page, "admin@demo.ecst.test");
  await page.goto("/system/structure");
  const add = page.getByRole("button", { name: "إضافة القسم" });
  await page.getByLabel("رمز القسم").first().fill("IT");
  await page.getByLabel("اسم القسم").first().fill("قسم مكرر");
  await add.click();
  const problem = page.getByRole("alert").first();
  await expect(problem).toBeVisible();
  const [button, notice] = [await add.boundingBox(), await problem.boundingBox()];
  expect(notice!.y - button!.y).toBeLessThan(120);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${info.project.name}-structure.png` });
  expect(await offscreen(page)).toEqual([]);
});
