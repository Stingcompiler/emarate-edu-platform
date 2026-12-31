import { expect, test } from "@playwright/test";

import { offscreen, signIn } from "./helpers";

/** A stopped cycle said nothing of the site, and its programmes read «يقبل» (owner, 2026-12-31). */
test("the cycles page says why applying is closed on the site", async ({ page }, info) => {
  const shot = async (name: string) => {
    if (!process.env.E2E_SHOTS) return;
    await page.waitForTimeout(400);
    await page.screenshot({
      path: `${process.env.E2E_SHOTS}/${info.project.name}-cycle-${name}.png`,
    });
  };
  await signIn(page, "head.registrar@demo.ecst.test");
  await page.goto("/admissions/cycles");
  const main = page.getByRole("main");
  await expect(main).toContainText("التقديم مفتوح على الموقع");
  expect(await offscreen(page)).toEqual([]);
  await shot("1-open");

  const name = `دورة منتهية ${info.project.name}`;
  const made = await page.evaluate(async (name) => {
    const token = document.cookie.match(/csrftoken=([^;]+)/)?.[1] ?? "";
    const send = async (url: string, body: object) =>
      (
        await fetch(url, {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-CSRFToken": token },
          body: JSON.stringify(body),
        })
      ).json();
    const all = async (url: string) => (await (await fetch(url)).json()).results;
    const day = 86_400_000;
    const cycle = await send("/api/v1/admission-cycles", {
      academic_year: (await all("/api/v1/academic-years"))[0].id,
      name,
      opens_at: new Date(Date.now() - 900 * day).toISOString(),
      closes_at: new Date(Date.now() - 800 * day).toISOString(),
    });
    const program = (await all("/api/v1/programs")).find(
      (p: { is_active: boolean }) => p.is_active,
    );
    await send("/api/v1/intakes", { cycle: cycle.id, program: program.id });
    return cycle.id as number;
  }, name);
  expect(made).toBeGreaterThan(0);

  await page.reload();
  await page.getByRole("button", { name, exact: true }).click();
  await expect(main).toContainText("التقديم مغلق على الموقع: انتهى موعد الدورة");
  await expect(main).toContainText("ينتظر فتح الدورة");
  await expect(main.getByText("يقبل", { exact: true })).toHaveCount(0);
  expect(await offscreen(page)).toEqual([]);
  await shot("2-over");

  await main.getByRole("button", { name: "حذف", exact: true }).click();
  await page.getByRole("button", { name: "حذف الدورة" }).click();
  await expect(page.getByRole("button", { name, exact: true })).toHaveCount(0);
});
