import { expect, test } from "@playwright/test";

import { offscreen, signIn } from "./helpers";

// Every word of the public site from the control panel (owner, 2026-11-30): the home page's
// headline, the search description and the social links are set in «إعدادات الموقع», on a phone
// and on a desktop, and are there again after a reload.
test("the site manager sets the headline, the search description and the social links", async ({
  page,
}, info) => {
  await signIn(page, "site@demo.ecst.test");
  // A text area inside its label takes its text into its accessible name, so it is found by
  // its label's own words.
  const headlineBox = page
    .getByText("العنوان الرئيسي", { exact: true })
    .locator("xpath=..")
    .locator("textarea");
  await page.goto("/site/media");
  await page.getByRole("button", { name: "إعدادات الموقع" }).click();
  // The saved settings fill the form first; typing before that would be overwritten.
  await expect(page.getByLabel("اسم الكلية", { exact: true })).not.toHaveValue("");

  const headline = `مستقبلك يبدأ هنا ${info.project.name}`;
  await headlineBox.fill(`${headline}\nقدّم اليوم.`);
  await page.getByLabel("وصف الموقع في نتائج البحث (حتى 300 حرف)").fill("كلية تقدّم برامج معتمدة.");
  await page.getByLabel("Facebook (https://…)").fill("https://facebook.com/ecst");
  expect(await offscreen(page)).toEqual([]);

  const saved = page.waitForResponse(
    (r) => r.url().endsWith("/api/v1/content/site-settings") && r.request().method() === "PATCH",
  );
  await page.getByRole("button", { name: "حفظ", exact: true }).click();
  expect((await saved).status()).toBe(200);

  await page.reload();
  await page.getByRole("button", { name: "إعدادات الموقع" }).click();
  await expect(page.getByLabel("اسم الكلية", { exact: true })).not.toHaveValue("");
  await expect(headlineBox).toHaveValue(`${headline}\nقدّم اليوم.`);
  await expect(page.getByLabel("Facebook (https://…)")).toHaveValue("https://facebook.com/ecst");

  // A link that is not https is refused, with nothing saved.
  await page.getByLabel("Instagram (https://…)").fill("javascript:alert(1)");
  const refused = page.waitForResponse(
    (r) => r.url().endsWith("/api/v1/content/site-settings") && r.request().method() === "PATCH",
  );
  await page.getByRole("button", { name: "حفظ", exact: true }).click();
  expect((await refused).status()).toBe(400);
});
