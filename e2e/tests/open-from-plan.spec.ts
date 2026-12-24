import { expect, type Page, test } from "@playwright/test";

import { choose, signIn } from "./helpers";

// 2026-12-25: a course the plan already has is opened in the term, and as a second section. The
// page could only write a new course, and refused a code it knew.

const main = (page: Page) => page.getByRole("main");

async function noSideScroll(page: Page) {
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth - innerWidth),
  ).toBeLessThanOrEqual(0);
}

/** Two courses in the plan, for the current term's semester, not open in any term. */
async function planned(page: Page, codes: string[]) {
  const get = async (path: string) => (await (await page.request.get(path)).json()).results;
  const [term] = await get("/api/v1/terms?is_current=true");
  const programmes = await get("/api/v1/programs?page_size=100");
  const bit = programmes.find((p: { code: string }) => p.code === "BIT");
  const csrf = (await page.context().cookies()).find((c) => c.name === "csrftoken")!.value;
  for (const code of codes) {
    const made = await page.request.post("/api/v1/courses", {
      headers: { "X-CSRFToken": csrf },
      data: {
        code,
        name_ar: `مادة الخطة ${code}`,
        credit_hours: 3,
        default_level: 1,
        default_term_order: term.order,
        program: bit.id,
      },
    });
    expect(made.status(), await made.text()).toBe(201);
  }
  return bit.name_ar as string;
}

test("courses of the plan open in the term, then as a second section", async ({ page }) => {
  const size = test.info().project.name;
  const [one, two] = size === "phone" ? ["PP801", "PP802"] : ["PD801", "PD802"];
  await signIn(page, "dept.manager@demo.ecst.test");
  const programme = await planned(page, [one!, two!]);
  await page.goto("/department/courses");

  const plan = page.locator("#open-from-plan");
  await plan.getByLabel("بحث في مواد الخطة").fill(one!.slice(0, 4));
  await expect(plan.locator("[data-plan-course]")).toHaveCount(2);
  await plan.getByLabel(/^تحديد الكل/).check();
  await noSideScroll(page);
  await plan.screenshot({ path: test.info().outputPath(`plan-${size}.png`) });
  await plan.getByRole("button", { name: "فتح المحدد في هذا الفصل (2)" }).click();
  await expect(plan.getByText(/فُتحت مادتان/)).toBeVisible();
  await expect(plan.locator("[data-plan-course]")).toHaveCount(0); // open: no longer waiting

  // The code typed as a new course is recognised, and opens as the next section.
  const form = page.locator("#new-offering");
  await choose(form.getByLabel("البرنامج"), programme);
  await form.getByLabel("رمز المادة").fill(one!.toLowerCase());
  await form.getByLabel("اسم المادة").fill("اسم آخر");
  await expect(form.getByText("موجودة بهذا الرمز في خطة البرنامج")).toBeVisible();
  await expect(form.getByRole("button", { name: "إضافة" })).toBeDisabled();
  await noSideScroll(page);
  await form.screenshot({ path: test.info().outputPath(`known-code-${size}.png`) });
  await form.getByRole("button", { name: /^افتحها شعبة/ }).click();
  await expect(form.getByLabel("رمز المادة")).toHaveValue("");
  await page.getByLabel("بحث في المواد", { exact: true }).fill(one!);
  await expect(main(page).locator("[data-level]")).toHaveCount(2);

  // Taken out of the term, a course stays in the plan; the plan's own button deletes it.
  await page.getByLabel("بحث في المواد", { exact: true }).fill(two!);
  await main(page)
    .getByRole("button", { name: `حذف مادة الخطة ${two}`, exact: true })
    .click();
  await page.getByRole("alertdialog").getByRole("button", { name: "إزالة من الفصل" }).click();
  await expect(main(page).locator("[data-level]")).toHaveCount(0);
  await plan.getByLabel("بحث في مواد الخطة").fill(two!);
  await expect(plan.locator(`[data-plan-course="${two}"]`)).toBeVisible();
  await plan.getByRole("button", { name: `حذف مادة الخطة ${two} من الخطة` }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "حذف من الخطة" }).click();
  await expect(plan.getByText("لا مادة بهذا الرمز أو الاسم.")).toBeVisible();
});
