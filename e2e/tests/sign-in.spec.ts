import { expect, test } from "@playwright/test";

import { PASSWORD, signIn } from "./helpers";

test("a student signs in with the university number and lands on Today", async ({ page }) => {
  await signIn(page, "26-IT-0001");
  await expect(page).toHaveURL("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("محمد");
  await expect(page.getByText("مستحق اليوم والغد")).toBeVisible();
});

test("a wrong password shows an Arabic error and stays on login", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("رقم النظام أو البريد").fill("26-IT-0001");
  await page.getByLabel("كلمة المرور", { exact: true }).fill(`${PASSWORD}-wrong`);
  await page.getByRole("button", { name: "تسجيل الدخول" }).click();
  await expect(page.getByText("غير صحيحة")).toBeVisible();
  await expect(page).toHaveURL(/\/login/);
});

test("staff land on their role's home", async ({ page }) => {
  await signIn(page, "dept.manager@demo.ecst.test");
  await expect(page).toHaveURL("/department");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("قسم");
});

// A refusal says what it is: the network, the account's own lock, or the connection (2026-12-25).
test("a refused sign-in names its reason", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("رقم النظام أو البريد").fill("26-IT-0001");
  await page.getByLabel("كلمة المرور", { exact: true }).fill("anything");
  const button = page.getByRole("button", { name: "تسجيل الدخول" });
  const answers = [
    [429, "throttled", "يدخل كثيرون من هذه الشبكة الآن"],
    [429, "locked", "انتظر 15 دقيقة"],
    [503, "busy", "البوابة لا تستجيب الآن"],
  ] as const;
  for (const [status, code, text] of answers) {
    await page.unroute("**/api/v1/auth/login");
    await page.route("**/api/v1/auth/login", (route) =>
      route.fulfill({ status, contentType: "application/json", body: JSON.stringify({ code }) }),
    );
    await button.click();
    await expect(page.getByText(text)).toBeVisible();
  }
  await page.unroute("**/api/v1/auth/login");
  await page.route("**/api/v1/auth/login", (route) => route.abort());
  await button.click();
  await expect(page.getByText("تعذّر الاتصال.")).toBeVisible();
  await expect(button).toBeEnabled();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});
