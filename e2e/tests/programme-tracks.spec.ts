import { type Browser, expect, type Page, test } from "@playwright/test";

import { choose, offscreen, signIn } from "./helpers";

// A programme that branches (owner, 2026-12-23): the system admin writes the tracks, the head
// says which course is for which, the student asks, the head approves, the site shows it.
// «phone» and «desktop» run each; what they add they take away again
// (the announcement stays with its author: nobody is left in its track).

const SITE = process.env.E2E_SITE_URL!;

async function shot(page: Page, name: string) {
  expect(await offscreen(page)).toEqual([]);
  await page.screenshot({
    path: test.info().outputPath(`${name}-${test.info().project.name}.png`),
    fullPage: true,
  });
}

async function call(page: Page, method: string, url: string, body?: unknown) {
  const csrf = (await page.context().cookies()).find((c) => c.name === "csrftoken")?.value ?? "";
  const res = await page.request.fetch(url, {
    method,
    headers: { "X-CSRFToken": csrf, "Content-Type": "application/json" },
    data: body === undefined ? undefined : JSON.stringify(body),
  });
  expect(res.status() < 400, `${method} ${url}: ${res.status()} ${await res.text()}`).toBe(true);
  return res.status() === 204 ? null : await res.json();
}

async function as(browser: Browser, who: string) {
  const { viewport, userAgent, deviceScaleFactor, isMobile, hasTouch, baseURL } =
    test.info().project.use;
  const context = await browser.newContext({
    viewport,
    userAgent,
    deviceScaleFactor,
    isMobile,
    hasTouch,
    baseURL: baseURL ?? test.info().config.projects[0]!.use.baseURL,
    locale: "ar",
  });
  const page = await context.newPage();
  await signIn(page, `${who}@demo.ecst.test`);
  return page;
}

test("tracks: defined, asked for, approved, and the courses follow", async ({ page, browser }) => {
  test.setTimeout(240_000);
  const code = `TR${test.info().project.name === "phone" ? 1 : 2}${Date.now() % 1000}`;
  await signIn(page, "admin@demo.ecst.test");
  const programs = (await call(page, "GET", "/api/v1/programs?page_size=100")).results;
  const bit = programs.find((p: { code: string }) => p.code === "BIT");
  const head = await as(browser, "dept.manager");
  const student = await as(browser, "student");
  const cleanup = async () => {
    const chosen = await call(head, "GET", "/api/v1/track-choices?state=chosen&page_size=100");
    const ids = chosen.results.map((r: { public_id: string }) => r.public_id);
    if (ids.length)
      await call(head, "POST", "/api/v1/track-choices", { students: ids, track: null });
    const mine = (await call(page, "GET", `/api/v1/offerings?search=${code}`)).results;
    for (const o of mine) {
      const enrolled = await call(
        page,
        "GET",
        `/api/v1/enrollments?offering=${o.id}&page_size=100`,
      );
      for (const e of enrolled.results) await call(page, "DELETE", `/api/v1/enrollments/${e.id}`);
      await call(page, "PATCH", `/api/v1/courses/${o.course_detail.id}`, { tracks: [] });
    }
    for (const t of (await call(page, "GET", `/api/v1/programs/${bit.id}`)).tracks)
      await call(page, "DELETE", `/api/v1/program-tracks/${t.id}`);
    await call(page, "PATCH", `/api/v1/programs/${bit.id}`, { tracks_from_semester: null });
  };
  try {
    // The system admin: the semester they start from, then their names.
    await page.goto("/system/structure");
    await page
      .getByRole("button", { name: /تقنية المعلومات/ })
      .first()
      .click();
    await page.locator(`[data-opener="program:${bit.id}:details"]`).click();
    const section = page.getByRole("region", { name: "التخصصات داخل البرنامج" });
    await choose(section.getByLabel("يبدأ التخصص من"), "الفصل الثاني — المستوى 1");
    for (const [ar, en] of [
      ["برمجيات", "Software"],
      ["شبكات", "Networks"],
    ] as const) {
      await section.getByLabel("تخصص جديد").fill(ar);
      await section.getByLabel("بالإنجليزية (اختياري)").fill(en);
      await section.getByRole("button", { name: "إضافة التخصص" }).click();
      await expect(section.getByRole("listitem").filter({ hasText: ar })).toBeVisible();
    }
    await shot(page, "admin-tracks");

    // The head: a course of the second semester, for «برمجيات» alone.
    await head.goto("/department/courses");
    const form = head.locator("#new-offering");
    await form.getByLabel("رمز المادة").fill(code);
    await form.getByLabel("اسم المادة").fill("هندسة برمجيات متقدمة");
    await choose(form.getByLabel("البرنامج"), bit.name_ar);
    await expect(form.getByRole("group", { name: "لمن هذه المادة" })).toBeHidden();
    await choose(form.getByLabel("الفصل الدراسي"), "الفصل الثاني — المستوى 1");
    await form.getByRole("button", { name: "تخصص برمجيات" }).click();
    await shot(head, "course-for-track");
    await form.getByRole("button", { name: "إضافة" }).click();
    await expect(head.getByText(/تخصص برمجيات/).first()).toBeVisible();

    // The student asks.
    await student.goto("/");
    const wish = student.getByRole("region", { name: "اختر تخصصك" });
    await wish.getByRole("button", { name: "برمجيات" }).click();
    await shot(student, "student-wish");
    await wish.getByRole("button", { name: "إرسال الرغبة" }).click();
    await expect(student.getByRole("heading", { name: "رغبتك: تخصص برمجيات" })).toBeVisible();
    await shot(student, "student-wished");

    // The head finds who waits from the list of students, and approves the wish.
    await head.goto("/department/students");
    await head.getByRole("link", { name: /اختيار التخصص/ }).click();
    await expect(head).toHaveURL(/\/students\/tracks$/);
    // The list left behind has a search box of the same name: wait for the page itself.
    await expect(head.getByRole("heading", { name: "اختيار التخصص", level: 1 })).toBeVisible();
    await head.getByLabel("بحث بالاسم أو رقم النظام").fill("26-IT-0001");
    await expect(head.getByRole("checkbox")).toHaveCount(1); // the search has answered
    await expect(head.getByText("رغبته")).toBeVisible();
    await head.getByRole("checkbox", { name: /^تحديد / }).check();
    await shot(head, "head-waiting");
    await head.getByRole("button", { name: "اعتماد رغباتهم" }).click();
    await head.getByRole("alertdialog").getByRole("button", { name: "اعتماد" }).click();
    await expect(head.getByText("لا نتائج")).toBeVisible();
    await head.getByRole("button", { name: /حُدِّد تخصصهم/ }).click();
    await expect(head.getByText("26-IT-0001")).toBeVisible();
    await shot(head, "head-chosen");
    await head.getByLabel("بحث بالاسم أو رقم النظام").fill("");
    await head.getByRole("button", { name: "بانتظار التخصص" }).click();
    await head.getByRole("checkbox", { name: "تحديد كل من في هذه الصفحة" }).check();
    await shot(head, "head-many");

    // The student is told, sees the track, and the choice is gone.
    await student.goto("/me");
    await expect(student.getByText(/تخصص برمجيات/).first()).toBeVisible();
    await expect(student.getByRole("heading", { name: /رغبتك/ })).toHaveCount(0);
    await shot(student, "student-me");
    await student.goto("/notifications");
    await expect(student.getByText("حُدِّد تخصصك").first()).toBeVisible();

    // The head writes to the students of one track: an announcement, then a notification.
    const title = `لقاء ${code}`;
    const only = `طلاب ${bit.name_ar} — تخصص برمجيات`;
    await head.goto("/announcements/new");
    await head.getByRole("radio", { name: only }).check();
    await head.getByLabel("العنوان").fill(title);
    await head.getByLabel("النص").fill("غدًا في القاعة الكبرى.");
    await shot(head, "announce-to-track");
    await head.getByRole("button", { name: "نشر الإعلان" }).click();
    await expect(head).toHaveURL(/\/announcements$/);
    await student.goto("/announcements");
    await expect(student.getByText(title).first()).toBeVisible();
    await head.goto("/notifications/new");
    const audience = head.getByLabel("طلاب مستوى أو تخصص محدد");
    await choose(audience.last(), `${bit.name_ar} — تخصص برمجيات · 1`);
    await expect(head.getByRole("button", { name: "إرسال الآن إلى 1 مستلم" })).toBeVisible();
    await shot(head, "notify-track");

    await head.goto(`/programs/${bit.id}`);
    await expect(head.getByText(/التخصصات/).first()).toBeVisible();
    await shot(head, "programme-page");
  } finally {
    await cleanup();
  }
});

// The demo's business programme branches from the fifth semester (backend seed_demo).
test("the site shows where the programme branches", async ({ page }) => {
  await page.goto(`${SITE}/ar/programs/BBA/`);
  const branch = page.locator("[data-tracks]");
  await expect(branch.getByRole("heading", { name: /الفصل الدراسي الخامس/ })).toBeVisible();
  const card = (name: string) =>
    branch.locator("> ul > li").filter({ has: page.getByRole("heading", { name }) });
  await expect(card("تخصص محاسبة")).toContainText("المراجعة");
  await expect(card("تخصص محاسبة")).toContainText("القانون التجاري");
  await expect(card("تخصص محاسبة")).not.toContainText("الإدارة الاستراتيجية");
  await expect(card("تخصص إدارة")).toContainText("الإدارة الاستراتيجية");
  // The common semesters stay above, once.
  await expect(page.getByText("الإحصاء للإداريين")).toHaveCount(1);
  await shot(page, "site-ar");
  await page.goto(`${SITE}/en/programs/BBA/`);
  await expect(branch.getByRole("heading", { name: "Accounting" })).toBeVisible();
  await shot(page, "site-en");
  // A programme without tracks shows its plan as before.
  await page.goto(`${SITE}/ar/programs/BIT/`);
  await expect(page.getByRole("heading", { name: "الخطة الدراسية" })).toBeVisible();
  await expect(branch).toHaveCount(0);
});
