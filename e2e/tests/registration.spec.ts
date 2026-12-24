import { expect, type Page, test } from "@playwright/test";

const START = "**/api/public/registration/start";
const VERIFY = "**/api/public/registration/verify";
const COMPLETE = "**/api/public/registration/complete";
const EMAIL = "someone@example.test";

// The server's part has its own tests (accounts/tests); here its answers are given, so that no
// demo record gets an account.
async function answer(page: Page, url: string, status: number, body: object) {
  await page.unroute(url);
  await page.route(url, (route) =>
    route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) }),
  );
}

async function askForCode(page: Page) {
  await answer(page, START, 200, {
    request_id: "11111111-1111-4111-8111-111111111111",
    detail: "",
  });
  await page.goto("/register");
  await page.getByRole("button", { name: "فهمت — أبدأ التسجيل" }).click();
  await page.getByLabel("التخصص").click();
  await page.getByRole("option").first().click();
  await page.locator('[role="radio"]:not([disabled])').first().click();
  await page.getByLabel("رقم النظام").fill("26-IT-0001");
  await page.getByLabel("الاسم الرباعي").fill("محمد أحمد علي حسن");
  await page.getByLabel("البريد الإلكتروني").fill(EMAIL);
  await page.getByRole("button", { name: "متابعة", exact: true }).click();
  await expect(page.getByLabel("رمز التحقق")).toBeVisible();
}

const passwordBox = (page: Page) => page.getByRole("textbox", { name: /^كلمة المرور/ });
const kept = (page: Page) => page.evaluate(() => sessionStorage.getItem("app:registration"));

// A student leaves for their email and the phone reloads the page on the way back (2026-12-24).
test("the sign-up goes on where it stopped after a reload", async ({ page }) => {
  await askForCode(page);
  await page.reload();
  await expect(page.getByText(EMAIL)).toBeVisible();
  await expect(page.getByRole("button", { name: /إعادة الإرسال بعد/ })).toBeDisabled();

  await answer(page, VERIFY, 200, { detail: "" });
  await page.getByLabel("رمز التحقق").fill("123456");
  await page.getByRole("button", { name: "متابعة", exact: true }).click();
  await expect(passwordBox(page)).toBeVisible();
  await passwordBox(page).fill("Not-kept-2026");
  await page.reload();
  // Whose account it is, since a lab's computer is shared; the code and password are not kept.
  await expect(page.getByText("26-IT-0001")).toBeVisible();
  await expect(passwordBox(page)).toHaveValue("");
  const saved = await kept(page);
  expect(saved).not.toContain("123456");
  expect(saved).not.toContain("Not-kept");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);

  await answer(page, COMPLETE, 201, { status: "active" });
  await passwordBox(page).fill("Not-kept-2026");
  await page.getByRole("button", { name: "إنشاء الحساب" }).click();
  await expect(page.getByText("تم إنشاء حسابك")).toBeVisible();
  expect(await kept(page)).toBeNull();
});

test("the next student on the device starts afresh", async ({ page }) => {
  await askForCode(page);
  await page.reload();
  await page.getByRole("button", { name: "البدء من جديد" }).click();
  await expect(page.getByLabel("رقم النظام")).toHaveValue("");
  await expect(page.getByLabel("البريد الإلكتروني")).toHaveValue("");
  expect(await kept(page)).toBeNull();
});

test("an old sign-up is not continued", async ({ page }) => {
  await askForCode(page);
  await page.evaluate(() => {
    const saved = JSON.parse(sessionStorage.getItem("app:registration")!) as { at: number };
    sessionStorage.setItem(
      "app:registration",
      JSON.stringify({ ...saved, at: saved.at - 31 * 60_000 }),
    );
  });
  await page.reload();
  await expect(page.getByRole("button", { name: "فهمت — أبدأ التسجيل" })).toBeVisible();
  expect(await kept(page)).toBeNull();
});

test("a busy network or a lost connection is not called a wrong code", async ({ page }) => {
  await askForCode(page);
  await answer(page, VERIFY, 429, { code: "throttled", detail: "طلبات كثيرة. حاول بعد قليل." });
  await page.getByLabel("رمز التحقق").fill("123456");
  await page.getByRole("button", { name: "متابعة", exact: true }).click();
  await expect(page.getByText("طلبات كثيرة. حاول بعد قليل.")).toBeVisible();

  await page.unroute(VERIFY);
  await page.route(VERIFY, (route) => route.abort());
  await page.getByRole("button", { name: "متابعة", exact: true }).click();
  await expect(page.getByText("تعذّر الاتصال.")).toBeVisible();
  // The button works again, and the step is still there.
  await expect(page.getByRole("button", { name: "متابعة", exact: true })).toBeEnabled();
  await expect(page.getByLabel("رمز التحقق")).toBeVisible();
});

test("a refused resend leaves the student at the code", async ({ page }) => {
  await page.clock.install();
  await askForCode(page);
  await answer(page, START, 429, { code: "throttled", detail: "طلبات كثيرة. حاول بعد قليل." });
  // One second at a time: each tick of the countdown sets the next.
  for (let i = 0; i < 61; i++) await page.clock.runFor(1000);
  await page.getByRole("button", { name: "إعادة إرسال الرمز" }).click();
  await expect(page.getByText("طلبات كثيرة. حاول بعد قليل.")).toBeVisible();
  await expect(page.getByLabel("رمز التحقق")).toBeVisible();
});
