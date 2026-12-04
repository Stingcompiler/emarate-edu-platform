import { existsSync, readFileSync } from "node:fs";
import path from "node:path";

import { type Browser, type BrowserContext, type Page, test } from "@playwright/test";

import { PASSWORD } from "../../e2e/tests/helpers";

/** Where the stills go (not in git: they are shot again with one command). */
export const OUT = path.resolve(
  __dirname,
  process.env.FILM_OUT ?? "../../Claude outputs/launch-film/shots",
);
export const SITE = process.env.E2E_SITE_URL ?? "http://localhost:4322";

export const PHONE = {
  viewport: { width: 390, height: 844 },
  deviceScaleFactor: 3,
  isMobile: true,
  hasTouch: true,
  // An Android phone: the install popup then offers «تثبيت» (an iPhone gets Safari's steps).
  userAgent:
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36",
};
export const DESK = { viewport: { width: 1280, height: 800 }, deviceScaleFactor: 2 };
export type Size = "desk" | "phone";

export async function settle(page: Page) {
  await page.waitForLoadState("networkidle").catch(() => {});
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(500);
}

/** `name.png` on the large screen, `name-m.png` on the phone. */
export const file = (name: string, size: Size) =>
  path.join(OUT, `${name}${size === "phone" ? "-m" : ""}.png`);

export async function open(browser: Browser, size: Size, theme?: string): Promise<BrowserContext> {
  const context = await browser.newContext({
    ...(size === "phone" ? PHONE : DESK),
    locale: "ar",
    timezoneId: "Africa/Khartoum",
    baseURL: test.info().project.use.baseURL,
  });
  // The phone is the installed app (warm); the large screen is a browser tab (light).
  const value = theme ?? (size === "phone" ? "warm" : "light");
  await context.addInitScript((v) => localStorage.setItem("ecst-theme", v), value);
  return context;
}

export async function signIn(page: Page, account: string) {
  await page.goto("/login");
  await page.getByLabel("رقم النظام أو البريد").fill(account);
  await page.getByLabel("كلمة المرور", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "تسجيل الدخول" }).click();
  await page.waitForURL((url) => !url.pathname.startsWith("/login"), { timeout: 30_000 });
  await settle(page);
}

/** A still that may fail without costing the others: the film is cut from what exists. */
export async function attempt(name: string, work: () => Promise<void>) {
  try {
    await work();
  } catch (error) {
    console.log(`MISSED ${name}: ${String(error).split("\n")[0]}`);
  }
}

/**
 * The demo data carries the built-in mark. With the college's own logo beside the stills
 * (`assets/college/logo-512.png`, the public icon its portal serves) the site manager uploads
 * it and makes it the logo, as the college did, so every still shows it. Once per run.
 */
const LOGO = path.resolve(OUT, "../assets/college/logo-512.png");
let logoSet = false;
export async function collegeLogo(browser: Browser) {
  if (logoSet || !existsSync(LOGO)) return;
  const context = await open(browser, "desk");
  const page = await context.newPage();
  await attempt("the college's logo", async () => {
    await signIn(page, "site@demo.ecst.test");
    await page.goto("/site/media");
    await settle(page);
    await page.getByRole("button", { name: "إعدادات الموقع" }).click();
    // The pick-one control is the portal's own (a button and a list), not a <select>.
    const row = page.locator("label", { hasText: "الشعار — في الموقع" });
    const logo = row.getByRole("button").or(row.getByRole("combobox")).first();
    await logo.waitFor();
    if ((await logo.textContent())?.includes("الشعار الافتراضي")) {
      await page.getByRole("button", { name: /^الوسائط/ }).click();
      const uploaded = page.waitForResponse(
        (r) => r.url().includes("/media") && r.request().method() === "POST",
      );
      await page
        .locator("input[type=file]")
        .first()
        .setInputFiles({ name: "college-logo.png", mimeType: "image/png", buffer: readLogo() });
      await uploaded;
      await settle(page);
      await page.getByRole("button", { name: "إعدادات الموقع" }).click();
      await logo.click();
      await page
        .getByRole("option", { name: /college-logo/ })
        .first()
        .click();
      await page.getByRole("button", { name: "حفظ", exact: true }).click();
      await page.getByText("حُفظت إعدادات الموقع").waitFor();
      // The public copy of the icons is cached for a minute.
      await page.waitForTimeout(1500);
    }
    logoSet = true;
  });
  await context.close();
}
const readLogo = () => readFileSync(LOGO);
