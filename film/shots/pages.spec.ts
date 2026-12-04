import { type Page, test } from "@playwright/test";

import { type Size, attempt, collegeLogo, file, open, settle, signIn } from "./common";

// The stills that need no more than opening a page: [name, path, words?], by account. A path
// that starts with «>» is opened from the page before it: the first link whose address holds
// it, followed by a number (a record, not «new»). `words` are typed into the page's text
// fields in order, so a form is shown as someone fills it; nothing is saved.
// Each is shot on the large screen (the main film) and on the phone (the vertical clips).
const SIZES: Size[] = ["desk", "phone"];
type Still = [name: string, path: string, words?: string[]];
const ACCOUNTS: [string, Still[]][] = [
  [
    "teacher@demo.ecst.test",
    [
      ["teacher-today", "/"],
      ["teacher-courses", "/courses"],
      ["teacher-course", ">/courses/"],
      ["teacher-lecture", ">/lectures/"],
      ["teacher-grading", "/grading"],
      ["teacher-submission", ">/submissions/"],
      [
        "teacher-assignment-new",
        "/assignments/new",
        [
          "الواجب الثاني: الحلقات التكرارية",
          "حلّ التمارين الخمسة في آخر المحاضرة، وارفع الحل في ملف PDF واحد.",
        ],
      ],
      [
        "teacher-lecture-new",
        "/lectures/new",
        [
          "المحاضرة الثالثة: الحلقات التكرارية",
          "حلقات for و while، مع أمثلة محلولة وتمارين للمراجعة.",
        ],
      ],
      ["teacher-exams", "/exams"],
      ["teacher-exam", ">/exams/"],
      ["teacher-exam-edit", ">/edit"],
      ["teacher-exam-new", "/exams/new", ["اختبار قصير 2 — الحلقات التكرارية"]],
      ["teacher-live", "/live"],
      ["teacher-live-new", "/live/new", ["مراجعة قبل الاختبار القصير"]],
      [
        "teacher-notify",
        "/notifications/new",
        ["تذكير بالاختبار القصير", "يفتح الاختبار غدًا العاشرة صباحًا، ومدته عشرون دقيقة."],
      ],
      ["teacher-teaching", "/me/teaching"],
      [
        "teacher-announce",
        "/announcements/new",
        ["تأجيل محاضرة الأحد", "تُؤجَّل محاضرة الأحد إلى الثلاثاء في الموعد نفسه."],
      ],
    ],
  ],
  [
    "dept.manager@demo.ecst.test",
    [
      ["dept-home", "/"],
      ["dept-dashboard", "/department"],
      ["dept-courses", "/department/courses"],
      ["dept-teachers", "/department/teachers"],
      ["dept-approvals", "/department/approvals"],
      ["dept-students", "/department/students"],
      ["dept-report", "/reports"],
    ],
  ],
  [
    "head.registrar@demo.ecst.test",
    [
      ["registrar-home", "/"],
      ["registrar-students", "/students"],
      ["registrar-student", ">/students/"],
      ["registrar-imports", "/student-imports"],
      ["registrar-import", ">/student-imports/"],
      ["registrar-promotion", "/student-promotion"],
      ["admissions-list", "/applications"],
      ["admissions-application", ">/applications/"],
      ["admissions-cycles", "/admissions/cycles"],
      ["admissions-report", "/reports/admissions"],
    ],
  ],
  [
    "results@demo.ecst.test",
    [
      ["results-home", "/"],
      ["results-imports", "/result-imports"],
      ["results-import", ">/result-imports/"],
      ["results-search", "/results/search"],
      ["results-settings", "/results/settings"],
    ],
  ],
  [
    "student.affairs@demo.ecst.test",
    [
      ["affairs-home", "/"],
      ["affairs-cases", "/cases"],
      ["affairs-case", ">/cases/"],
      ["affairs-report", "/reports/affairs"],
    ],
  ],
  [
    "site@demo.ecst.test",
    [
      ["sitedesk-home", "/"],
      ["sitedesk-site", "/site"],
      ["sitedesk-news", ">/site/news/"],
      ["sitedesk-media", "/site/media"],
    ],
  ],
  [
    "hr@demo.ecst.test",
    [
      ["hr-home", "/"],
      ["hr-teachers", "/hr/teachers"],
      ["hr-report", "/hr/report"],
    ],
  ],
  [
    "admin@demo.ecst.test",
    [
      ["admin-home", "/"],
      ["admin-users", "/system/users"],
      ["admin-roles", "/system/roles"],
      ["admin-structure", "/system/structure"],
      ["admin-audit", "/audit"],
      ["admin-settings", "/system/settings"],
    ],
  ],
];

// The public site as visitors see it: the college's own, live (public pages, no sign-in). The
// demo copy marks its texts «مثال» and its pictures «SAMPLE IMAGE». `FILM_SITE` points elsewhere.
const LIVE = process.env.FILM_SITE ?? "https://eust.edu.sd";
const SITE_PAGES: [string, string][] = [
  ["site-home", "/ar/"],
  ["site-programs", "/ar/programs/"],
  ["site-program", ">programs"],
  ["site-admissions", "/ar/admissions/"],
  ["site-news", "/ar/news/"],
  ["site-events", "/ar/events/"],
  ["site-parents", "/ar/parents/"],
  ["site-contact", "/ar/contact/"],
  ["site-about", "/ar/about/"],
  ["site-home-en", "/en/"],
];

async function visit(page: Page, target: string) {
  if (target.startsWith(">")) {
    const part = target.slice(1);
    const links = page.locator(`main a[href*='${part}']:visible`);
    const hrefs = await links.evaluateAll((all) => all.map((a) => a.getAttribute("href") ?? ""));
    const index = hrefs.findIndex((href) => new RegExp(`${part}\\d*$|${part}\\d+`).test(href));
    await links.nth(Math.max(index, 0)).click({ timeout: 8000 });
  } else {
    await page.goto(target);
  }
  await settle(page);
}

async function type(page: Page, words: string[]) {
  const fields = page.locator(
    "main input[type=text]:visible, main input:not([type]):visible, main textarea:visible",
  );
  for (const [i, text] of words.entries()) await fields.nth(i).fill(text);
  await page.waitForTimeout(300);
}

test.beforeAll(({ browser }) => collegeLogo(browser));

for (const size of SIZES) {
  for (const [account, pages] of ACCOUNTS) {
    test(`${account} (${size})`, async ({ browser }) => {
      const context = await open(browser, size);
      const page = await context.newPage();
      await signIn(page, account);
      for (const [name, target, words] of pages)
        await attempt(name, async () => {
          await visit(page, target);
          if (words) await type(page, words);
          await page.screenshot({ path: file(name, size) });
        });
      await context.close();
    });
  }

  test(`the public site (${size})`, async ({ browser }) => {
    const context = await open(browser, size, "light");
    const page = await context.newPage();
    for (const [name, target] of SITE_PAGES)
      await attempt(name, async () => {
        if (target.startsWith(">")) {
          // A programme's page: the first one the programmes page lists.
          const href = await page
            .locator("main a[href*='/programs/']")
            .evaluateAll(
              (all) =>
                all
                  .map((a) => (a as HTMLAnchorElement).href)
                  .find((h) => /\/programs\/[^/]+\/?$/.test(new URL(h).pathname)) ?? "",
            );
          await page.goto(href);
        } else await page.goto(LIVE + target);
        await settle(page);
        // Images below the fold load as they come into view: walk the page once.
        await page.evaluate(async () => {
          for (let y = 0; y < document.body.scrollHeight; y += 600) {
            scrollTo(0, y);
            await new Promise((resolve) => setTimeout(resolve, 120));
          }
          scrollTo(0, 0);
        });
        await page.waitForTimeout(600);
        await page.screenshot({ path: file(name, size) });
        await page.screenshot({ path: file(`${name}-tall`, size), fullPage: true });
      });
    await context.close();
  });
}
