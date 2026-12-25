import { expect, test } from "@playwright/test";

import { choose, offscreen, signIn } from "./helpers";

/** The editor was a row under the course whose fields lay over each other on large screens and
 * pushed the page aside (owner, 2026-12-25). */
test("a course is corrected in a dialog, and a refusal shows under its field", async ({
  page,
}, info) => {
  const shot = (name: string) =>
    process.env.E2E_SHOTS &&
    page.screenshot({ path: `${process.env.E2E_SHOTS}/${info.project.name}-edit-${name}.png` });
  await signIn(page, "admin@demo.ecst.test");
  await page.goto("/department/courses");
  const open = (name: string) => page.getByRole("button", { name: `تعديل ${name}`, exact: true });
  const dialog = page.getByRole("dialog", { name: "تعديل المادة" });
  const save = dialog.getByRole("button", { name: "حفظ" });

  await open("محاسبة التكاليف").click();
  await expect(dialog.getByRole("button", { name: "تخصص محاسبة" })).toBeVisible();
  await page.waitForTimeout(400); // the dialog has finished rising
  await shot("1-open");
  expect(await offscreen(page)).toEqual([]);
  // Refused here, before anything is sent.
  await dialog.getByLabel("الساعات المعتمدة").fill("٢٠");
  await save.click();
  await expect(dialog).toContainText("الساعات من 1 إلى 12.");
  await dialog.getByLabel("الساعات المعتمدة").fill("٣");
  // Refused by the server: the code of another course of the programme.
  await dialog.getByLabel("رمز المادة").fill("ba100");
  await save.click();
  await expect(dialog).toContainText("في هذا البرنامج مادة بهذا الرمز.");
  await shot("2-refused");
  await dialog.getByRole("button", { name: "إلغاء" }).click();
  await expect(dialog).toBeHidden();

  // Saved, and put back for the tests that read it.
  const edit = async (from: string, to: string, semester: RegExp, section: string) => {
    await open(from).click();
    await dialog.getByLabel("اسم المادة").fill(to);
    await choose(dialog.getByRole("combobox", { name: "الفصل في الخطة" }), semester);
    await dialog.getByLabel("الشعبة").fill(section);
    await save.click();
    await expect(dialog).toBeHidden();
    await expect(open(to)).toBeVisible();
  };
  await edit("القانون التجاري", "القانون التجاري 1", /الفصل السادس/, "C");
  const row = page.locator("[data-level]").filter({ has: open("القانون التجاري 1") });
  await expect(row).toContainText("شعبة C");
  await expect(row).toContainText("الفصل السادس");
  await edit("القانون التجاري 1", "القانون التجاري", /الفصل الخامس/, "A");
});
