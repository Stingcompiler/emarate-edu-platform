import { type Page, expect, test } from "@playwright/test";

import { choose, offscreen, signIn } from "./helpers";

/** «انضمام» opened a page of the portal with a second button, and that one a tab sent on by a
 * script, which a phone never hands to the Zoom app (owner, 2026-12-28). Every way in is now the
 * meeting's own link. */
const MEETING = "https://us05web.zoom.us/j/8123?pwd=aB.1";

const call = (page: Page, method: string, path: string, body?: object) =>
  page.evaluate(
    async ([m, p, b]) => {
      const csrf = decodeURIComponent(/(?:^|; )csrftoken=([^;]+)/.exec(document.cookie)?.[1] ?? "");
      const r = await fetch(p as string, {
        method: m as string,
        headers: { "X-CSRFToken": csrf, "Content-Type": "application/json" },
        body: b ? JSON.stringify(b) : undefined,
      });
      return { status: r.status, json: await r.json() };
    },
    [method, path, body] as const,
  );

test("joining a session opens the meeting itself", async ({ page, browser }, info) => {
  const shot = async (p: Page, name: string) => {
    if (!process.env.E2E_SHOTS) return;
    await p.waitForTimeout(400);
    await p.screenshot({ path: `${process.env.E2E_SHOTS}/${info.project.name}-live-${name}.png` });
  };
  const title = `بث زووم ${info.project.name}`;
  await signIn(page, "teacher@demo.ecst.test");
  await page.goto("/live/new");
  await page.getByLabel("العنوان", { exact: true }).fill(title);
  await choose(page.getByRole("combobox", { name: "المادة", exact: true }), /^IT101/);
  const link = page.getByLabel("رابط الاجتماع");
  const save = page.getByRole("button", { name: "حفظ الجلسة" });
  // The site's address opens no meeting.
  await link.fill("https://meet.google.com/");
  await expect(save).toBeDisabled();
  await expect(page.getByRole("main")).toContainText("هذا عنوان موقع Meet لا رابط اجتماع");
  // The whole invitation: its link is found, and it is Zoom whatever was chosen.
  await link.fill(`Join Zoom Meeting ${MEETING} Meeting ID: 812 3`);
  expect(await offscreen(page)).toEqual([]);
  await shot(page, "1-new");
  const saved = page.waitForResponse(
    (r) => r.url().endsWith("/api/v1/live-sessions") && r.request().method() === "POST",
  );
  await save.click();
  const session = await (await saved).json();
  expect([session.provider, session.open_url]).toEqual(["zoom", MEETING]);
  await expect(page).toHaveURL(/\/live$/);

  const path = `/api/v1/live-sessions/${session.public_id}`;
  const at = (minutes: number) => new Date(Date.now() + minutes * 60_000).toISOString();
  const context = await browser.newContext({ ...info.project.use });
  try {
    const student = await context.newPage();
    await context.route("https://us05web.zoom.us/**", (r) => r.fulfill({ body: "ZOOM" }));
    await signIn(student, "26-IT-0001");
    // Tomorrow's: when it opens, and no link yet.
    await student.goto("/live");
    await expect(student.getByText(title)).toBeVisible();
    await expect(student.getByText("يُفتح الرابط").first()).toBeVisible();
    await expect(student.locator(`a[href="${MEETING}"]`)).toHaveCount(0);
    await shot(student, "2-later");

    expect((await call(page, "PATCH", path, { starts_at: at(-60), ends_at: at(60) })).status).toBe(
      200,
    );
    for (const [name, url] of [
      ["3-today", "/"],
      ["4-live", "/live"],
      ["5-course", `/courses/${session.offering}`],
    ] as const) {
      await student.goto(url);
      const join = student.locator(`main a[href="${MEETING}"]:visible`);
      await expect(join.filter({ hasText: "انضمام عبر Zoom" }).first()).toBeVisible();
      expect(await offscreen(student)).toEqual([]);
      await shot(student, name);
      const opened = context.waitForEvent("page");
      await join.filter({ hasText: "انضمام عبر Zoom" }).first().click();
      const meeting = await opened;
      await expect(meeting).toHaveURL(MEETING);
      await meeting.close();
    }
    // The teacher's own day leads there too.
    await page.goto("/");
    await expect(page.locator(`main a[href="${MEETING}"]:visible`).first()).toBeVisible();
    await shot(page, "6-teacher");
  } finally {
    await call(page, "PATCH", path, { starts_at: at(-3000), ends_at: at(-2900) });
    await context.close();
  }
});

test("«موادي» narrows by programme and semester", async ({ page }, info) => {
  await signIn(page, "teacher@demo.ecst.test");
  await page.goto("/courses");
  const cards = page.getByRole("main").locator('a[href^="/courses/"]');
  await expect(cards.filter({ hasText: "الفصل الأول" }).first()).toBeVisible();
  const all = await cards.count();
  await expect(page.getByRole("combobox", { name: "التخصص" })).toBeVisible();
  expect(await offscreen(page)).toEqual([]);
  if (process.env.E2E_SHOTS)
    await page.screenshot({ path: `${process.env.E2E_SHOTS}/${info.project.name}-mine.png` });
  await choose(page.getByRole("combobox", { name: "التخصص" }), /بكالوريوس/);
  await choose(page.getByRole("combobox", { name: "الفصل الدراسي" }), /الفصل الثالث/);
  await expect(page).toHaveURL(/program=\d+.*semester=3|semester=3.*program=\d+/);
  await expect(cards.filter({ hasText: "الفصل الأول" })).toHaveCount(0);
  const left = await cards.count();
  expect(left).toBeGreaterThan(0);
  expect(left).toBeLessThan(all);
  // The address keeps it.
  await page.reload();
  await expect(cards).toHaveCount(left);
});
