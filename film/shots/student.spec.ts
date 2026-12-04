import path from "node:path";

import { type Page, test } from "@playwright/test";

import { PASSWORD } from "../../e2e/tests/helpers";

/** The stills of the student's chapter: a phone, the demo student, the real pages. */
const OUT = path.resolve(
  __dirname,
  process.env.FILM_OUT ?? "../../Claude outputs/launch-film/shots",
);
const PHONE = {
  viewport: { width: 390, height: 844 },
  deviceScaleFactor: 3,
  isMobile: true,
  hasTouch: true,
  // An Android phone: the install popup then offers «تثبيت» (an iPhone gets Safari's steps).
  userAgent:
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36",
};
const HIDE_TABS = "nav.fixed[aria-label='التنقل الرئيسي'] { visibility: hidden !important; }";

async function settle(page: Page) {
  await page.waitForLoadState("networkidle").catch(() => {});
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(500);
}
const shot = (page: Page, name: string) => page.screenshot({ path: path.join(OUT, `${name}.png`) });
/** The whole page as one tall image, without the docked tab bar (the film lays it on top). */
async function tall(page: Page, name: string) {
  const style = await page.addStyleTag({ content: HIDE_TABS });
  await page.screenshot({ path: path.join(OUT, `${name}-tall.png`), fullPage: true });
  await style.evaluate((node) => node.remove());
}
async function theme(page: Page, value: "light" | "warm" | "dark") {
  await page.evaluate((v) => localStorage.setItem("ecst-theme", v), value);
  await page.reload();
  await settle(page);
}

test("the student's chapter", async ({ browser }) => {
  const context = await browser.newContext({
    ...PHONE,
    locale: "ar",
    timezoneId: "Africa/Khartoum",
    baseURL: test.info().project.use.baseURL,
  });
  // The popup hides from a driven browser (it covers the form in the tests); the film shows it.
  await context.addInitScript(() =>
    Object.defineProperty(navigator, "webdriver", { get: () => false }),
  );
  const page = await context.newPage();

  await page.goto("/register");
  await settle(page);
  await shot(page, "register");

  await page.goto("/login");
  await settle(page);
  await shot(page, "login");
  await page.evaluate(() => {
    const offer = Object.assign(new Event("beforeinstallprompt", { cancelable: true }), {
      prompt: () => Promise.resolve(),
      userChoice: Promise.resolve({ outcome: "dismissed" }),
    });
    window.dispatchEvent(offer);
  });
  await page.getByRole("dialog").waitFor();
  await page.waitForTimeout(600);
  await shot(page, "install");
  await page.getByRole("button", { name: "ليس الآن" }).click();
  await page.getByLabel("رقم النظام أو البريد").fill("26-IT-0001");
  await page.getByLabel("كلمة المرور", { exact: true }).fill(PASSWORD);
  await shot(page, "login-filled");
  await page.getByRole("button", { name: "تسجيل الدخول" }).click();
  await page.waitForURL((url) => !url.pathname.startsWith("/login"));

  // The installed app opens warm.
  await theme(page, "warm");
  await shot(page, "today");
  await tall(page, "today");
  await page
    .locator("nav.fixed[aria-label='التنقل الرئيسي']")
    .screenshot({ path: path.join(OUT, "tabs.png") });

  await page.goto("/courses");
  await settle(page);
  await shot(page, "courses");

  await page
    .getByRole("link", { name: /مقدمة في البرمجة/ })
    .first()
    .click();
  await settle(page);
  await shot(page, "course");

  await page.locator("main a[href^='/lectures/']").first().click();
  await settle(page);
  await shot(page, "lecture");

  await page.goto("/tasks");
  await settle(page);
  await shot(page, "tasks");
  await tall(page, "tasks");
  // A graded one: the mark and the teacher's note.
  await page
    .getByRole("link", { name: /تمرين قصير/ })
    .first()
    .click();
  await settle(page);
  await shot(page, "graded");
  await page.goto("/tasks");
  await page
    .getByRole("link", { name: /الواجب الأول/ })
    .first()
    .click();
  await settle(page);
  await shot(page, "assignment");

  await page.goto("/results");
  await settle(page);
  await shot(page, "results");
  await tall(page, "results");

  await page.goto("/announcements");
  await settle(page);
  await shot(page, "announcements");
  await page.goto("/live");
  await settle(page);
  await shot(page, "live");
  await page.goto("/me");
  await settle(page);
  await shot(page, "me");

  await page.goto("/exams");
  await settle(page);
  await page.locator("main a[href^='/exams/']").first().click();
  await settle(page);
  await shot(page, "exam-intro");
  await page.getByRole("button", { name: "ابدأ الاختبار" }).click();
  await settle(page);
  await shot(page, "exam-q1");
  const option = page.getByRole("radio").first();
  if (await option.count()) {
    await option.check({ force: true }).catch(() => option.click({ force: true }));
    await page.waitForTimeout(500);
    await shot(page, "exam-q1-answered");
  }

  await page.goto("/");
  await theme(page, "dark");
  await shot(page, "today-dark");
  await theme(page, "light");
  await shot(page, "today-light");
});
