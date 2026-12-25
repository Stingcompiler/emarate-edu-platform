import { type Page, expect, test } from "@playwright/test";

import { choose, offscreen, signIn } from "./helpers";

/** The overview's four buttons put new work in the teacher's first course without asking, and a
 * lecture had to be saved before its files (owner, 2026-12-25). */
const quick = (page: Page, name: string) =>
  page.getByRole("main").getByRole("link", { name, exact: true }).click();

test("a lecture and its resources are made in one form, in the course the teacher picks", async ({
  page,
}, info) => {
  const shot = async (name: string) => {
    if (!process.env.E2E_SHOTS) return;
    await page.waitForTimeout(400);
    const path = `${process.env.E2E_SHOTS}/${info.project.name}-create-${name}.png`;
    await page.screenshot({ path, fullPage: true });
  };
  const title = `محاضرة من نموذج واحد ${info.project.name}`;
  await signIn(page, "teacher@demo.ecst.test");
  await page.goto("/");
  await expect(
    page.getByRole("main").getByRole("link", { name: "محاضرة", exact: true }),
  ).toBeVisible();
  await shot("0-today");
  await quick(page, "محاضرة");

  const course = page.getByRole("combobox", { name: "المادة" });
  const publish = page.getByRole("button", { name: "نشر المحاضرة" });
  await expect(course).toContainText("اختر المادة");
  await page.getByLabel("العنوان", { exact: true }).fill(title);
  await expect(publish).toBeDisabled();
  await expect(page.getByRole("main")).toContainText("اختر المادة");
  await choose(course, /IT101/);

  await page
    .locator('input[type="file"]:not([accept])')
    .setInputFiles({ name: "ملخص.pdf", mimeType: "application/pdf", buffer: PDF });
  await page.getByLabel("عنوان الرابط").fill("مرجع");
  await expect(publish).toBeDisabled();
  await page.getByLabel("الرابط", { exact: true }).fill("https://example.org/ref");
  await expect(page.getByRole("main")).toContainText("يُرفع عند الحفظ");
  expect(await offscreen(page)).toEqual([]);
  await shot("1-lecture");

  // The file does not go up the first time: nothing is lost, and nothing is made twice.
  await page.route("**/api/v1/files", (route) => route.abort(), { times: 1 });
  await publish.click();
  await expect(page.getByRole("alert").filter({ hasText: "حُفظت المحاضرة مسودة" })).toBeVisible();
  await expect(course).toBeDisabled();
  await shot("2-failed");
  await publish.click();
  await expect(page).toHaveURL(/\/lectures\/[0-9a-f-]+\/edit$/);
  await expect(page.getByText("منشورة", { exact: true })).toBeVisible();
  await expect(page.getByText("ملخص.pdf")).toBeVisible();
  await expect(page.getByText("مرجع", { exact: true })).toBeVisible();
  await shot("3-saved");

  const left = await page.evaluate(async (wanted) => {
    const found = await (
      await fetch(`/api/v1/lectures?search=${encodeURIComponent(wanted)}`)
    ).json();
    const csrf = decodeURIComponent(/(?:^|; )csrftoken=([^;]+)/.exec(document.cookie)?.[1] ?? "");
    for (const l of found.results)
      await fetch(`/api/v1/lectures/${l.public_id}`, {
        method: "DELETE",
        headers: { "X-CSRFToken": csrf },
      });
    return found.results.map((l: { resources: unknown[] }) => l.resources.length);
  }, title);
  expect(left).toEqual([2]);
});

test("an assignment, a session and an announcement ask where they go", async ({ page }, info) => {
  const shot = async (name: string) => {
    if (!process.env.E2E_SHOTS) return;
    await page.waitForTimeout(400);
    const path = `${process.env.E2E_SHOTS}/${info.project.name}-create-${name}.png`;
    await page.screenshot({ path, fullPage: true });
  };
  await signIn(page, "teacher@demo.ecst.test");
  await page.goto("/");
  await quick(page, "واجب");
  const course = page.getByRole("combobox", { name: "المادة" });
  const lecture = page.getByRole("combobox", { name: /مرتبط بمحاضرة/ });
  await expect(course).toContainText("اختر المادة");
  await expect(lecture).toBeDisabled();
  await choose(course, /IT101/);
  await lecture.click();
  expect(await page.getByRole("option").count()).toBeGreaterThan(1);
  await page.getByRole("option").nth(1).click();
  await expect(lecture).not.toContainText("بلا");
  // Another course: its lecture does not come along.
  await choose(course, /IT100/);
  await expect(lecture).toContainText("بلا");
  expect(await offscreen(page)).toEqual([]);
  await shot("4-assignment");

  await page.goto("/live/new");
  await expect(course).toContainText("اختر المادة");
  await expect(page.getByRole("button", { name: "حفظ الجلسة" })).toBeDisabled();
  await shot("5-live");

  await page.goto("/announcements/new");
  await expect(page.getByRole("radio").first()).toBeVisible();
  await expect(page.locator('input[type="radio"]:checked')).toHaveCount(0);
  await shot("6-announcement");

  // From a course's page the course is the one it came from.
  await page.goto("/courses");
  await page
    .getByRole("main")
    .getByRole("link", { name: /IT\s*101/ })
    .first()
    .click();
  await expect(page).toHaveURL(/\/courses\/\d+/);
  const id = /courses\/(\d+)/.exec(page.url())![1];
  for (const [name, path] of [
    ["جلسة بث", "/live/new"],
    ["محاضرة", "/lectures/new"],
    ["واجب", "/assignments/new"],
  ]) {
    await page.goto(`/courses/${id}`);
    await quick(page, name!);
    await expect(page).toHaveURL(new RegExp(`${path}\\?offering=${id}$`));
    await expect(course).toContainText("IT101");
  }
  await page.goto(`/announcements/new?offering=${id}`);
  await expect(page.locator('input[type="radio"]:checked')).toHaveCount(1);
});

const PDF = Buffer.from(
  "%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 99 99]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n",
);
