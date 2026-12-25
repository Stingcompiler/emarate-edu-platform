import { expect, test } from "@playwright/test";

import { offscreen, signIn } from "./helpers";

/** Business administration has no staff of its own in the demo data: its picker used to open empty
 * (owner, 2026-12-25). */
test("a teacher from outside the programme is assigned, then taken off", async ({ page }, info) => {
  const shot = (name: string) =>
    process.env.E2E_SHOTS &&
    page.screenshot({ path: `${process.env.E2E_SHOTS}/${info.project.name}-assign-${name}.png` });
  await signIn(page, "admin@demo.ecst.test");
  await page.goto("/department/courses");
  const slot = page.getByRole("button", { name: "تعيين الأستاذ: مبادئ الإدارة" });
  await slot.click();
  const dialog = page.getByRole("dialog", { name: "تعيين أستاذ" });
  await expect(dialog.getByRole("radio").first()).toBeVisible();
  await expect(dialog).toContainText("من خارج البرنامج");
  await shot("1-open");
  await dialog.getByRole("button", { name: "تعيين", exact: true }).click();
  await expect(dialog).toContainText("اختر من القائمة أولًا");
  await dialog.getByRole("radio", { name: /سلمى الخضر/ }).check();
  await expect(dialog).toContainText("التعيين يضيف د. سلمى الخضر");
  await shot("2-chosen");
  await dialog.getByRole("button", { name: "تعيين", exact: true }).click();
  await expect(dialog).toBeHidden();
  await expect(slot).toBeHidden();
  expect(await offscreen(page)).toEqual([]);
  await shot("3-done");
  await page.getByRole("button", { name: "إزالة الأستاذ من مبادئ الإدارة" }).click();
  await shot("4-remove");
  await page.getByRole("alertdialog").getByRole("button", { name: "إزالة" }).click();
  await expect(slot).toBeVisible();
  // Off the programme's staff again: the site lists them, and other tests count on none here.
  await page.goto("/department/teachers");
  await page.getByRole("button", { name: /سلمى الخضر/ }).click();
  await page.getByRole("button", { name: "إزالة", exact: true }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "إزالة" }).click();
  await expect(page.getByText("لا أعضاء.")).toBeVisible();
});
