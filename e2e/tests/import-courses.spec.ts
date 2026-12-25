import { expect, type Page, test } from "@playwright/test";

import { signIn } from "./helpers";

// 2026-12-25: a programme's courses come from a file: shown row by row, then applied.

async function noSideScroll(page: Page) {
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth - innerWidth),
  ).toBeLessThanOrEqual(0);
}

test("a programme's courses are imported from a file", async ({ page }) => {
  const size = test.info().project.name;
  const p = size === "phone" ? "IP" : "ID";
  await signIn(page, "dept.manager@demo.ecst.test");
  const programmes = await (await page.request.get("/api/v1/programs?page_size=100")).json();
  const bit = programmes.results.find((x: { code: string }) => x.code === "BIT");
  await page.goto(`/programs/${bit.id}`);
  await page.getByRole("button", { name: "استيراد المواد من ملف" }).click();
  const box = page.locator("[data-import-courses]");
  const csv = (...rows: string[]) => ({
    name: "plan.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(
      ["رمز المادة,اسم المادة,الساعات,المستوى,الفصل الدراسي", ...rows].join("\n"),
    ),
  });
  const file = box.locator("input[type=file]");

  await file.setInputFiles(
    csv(`${p}1,مادة الملف ${p}1,3,1,1`, `${p}2,مادة الملف ${p}2,3,,4`, `${p}3,بلا فصل,3,,`),
  );
  await expect(box.getByRole("button", { name: "إضافة 2" })).toBeVisible();
  await expect(box.getByRole("button", { name: "خطأ 1" })).toBeVisible();
  await expect(box.getByText(/المستوى 2 · الفصل الرابع/)).toBeVisible();
  await expect(page.getByRole("heading", { name: /مواد البرنامج/ })).toBeVisible();
  await noSideScroll(page);
  await box.screenshot({ path: test.info().outputPath(`import-${size}.png`) });
  await box.getByRole("button", { name: "اعتماد (2)" }).click();
  await expect(box.getByText(/أُضيفت 2 وعُدّلت 0/)).toBeVisible();
  await expect(page.getByText(`مادة الملف ${p}2`)).toBeVisible();

  // The corrected file again: what is there is not repeated, and a change shows old and new.
  await file.setInputFiles(csv(`${p}1,اسم جديد ${p}1,3,1,1`, `${p}2,مادة الملف ${p}2,3,,4`));
  await expect(box.getByText(`الاسم: مادة الملف ${p}1 ← اسم جديد ${p}1`)).toBeVisible();
  await expect(box.getByRole("button", { name: "بلا تغيير 1" })).toBeVisible();
  await noSideScroll(page);

  await file.setInputFiles({
    name: "x.xlsx",
    mimeType: "application/zip",
    buffer: Buffer.from("x"),
  });
  await expect(box.getByText(/تعذّرت قراءة الملف/)).toBeVisible();
});
