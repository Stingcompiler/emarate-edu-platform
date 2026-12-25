import { expect, test } from "@playwright/test";

import { choose, offscreen, signIn } from "./helpers";

/** Years were not on the page at all, and neither they nor the terms could be removed (owner,
 * 2026-12-25). */
test("a year and a term added by mistake are removed; one in use is not", async ({
  page,
}, info) => {
  const shot = (name: string) =>
    process.env.E2E_SHOTS &&
    page.screenshot({ path: `${process.env.E2E_SHOTS}/${info.project.name}-years-${name}.png` });
  const yes = () =>
    page.getByRole("alertdialog").getByRole("button", { name: "حذف", exact: true }).click();
  const year = info.project.name === "phone" ? "2041/2042" : "2043/2044";
  const from = year.slice(0, 4);
  await signIn(page, "admin@demo.ecst.test");
  await page.goto("/system/structure");

  const card = page.getByRole("button", { name: "إضافة العام" }).locator("..");
  await card.getByLabel("اسم العام").fill(year);
  await card.getByLabel("البداية").fill(`${from}-09-01`);
  await card.getByLabel("النهاية").fill(`${Number(from) + 1}-07-31`);
  await card.getByRole("button", { name: "إضافة العام" }).click();
  const row = page.locator(`[data-year="${year}"]`);
  await expect(row).toContainText("لا فصول في هذا العام.");

  await choose(page.getByRole("combobox", { name: "العام", exact: true }), year);
  const add = page.getByRole("button", { name: "إضافة الفصل" }).locator("..");
  await add.getByLabel("البداية").fill(`${from}-09-01`);
  await add.getByLabel("النهاية").fill(`${Number(from) + 1}-01-31`);
  await add.getByRole("button", { name: "إضافة الفصل" }).click();
  const removeTerm = row.getByRole("button", { name: /^حذف الفصل/ });
  await expect(removeTerm).toBeVisible();

  // The year still holds a term: refused beside it.
  await row.getByRole("button", { name: `حذف العام ${year}` }).click();
  await yes();
  await expect(row).toContainText("احذف ما فيه أولًا: الفصول (1)");
  expect(await offscreen(page)).toEqual([]);
  await shot("1-refused");

  await removeTerm.click();
  await yes();
  await expect(row).toContainText("لا فصول في هذا العام.");
  await row.getByRole("button", { name: `حذف العام ${year}` }).click();
  await shot("2-confirm");
  await yes();
  await expect(row).toHaveCount(0);

  // The current term and its year offer no removal.
  const current = page.locator("[data-year]").filter({ hasText: "الحالي" });
  await expect(current).toHaveCount(1);
  await expect(current.getByRole("button", { name: /^حذف العام/ })).toHaveCount(0);
});
