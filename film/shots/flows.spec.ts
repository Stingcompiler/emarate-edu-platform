import { expect, test } from "@playwright/test";

import { choose, fillDate, lastCode } from "../../e2e/tests/helpers";
import { attempt, collegeLogo, file, open, settle, signIn } from "./common";

// The stills that need a story: an application from the visitor's phone to the office's
// decision and back, the strip shown without a connection, and the backups list.
const PDF = Buffer.from("%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n");
const NAME = "سلمى عثمان الأمين";

test.beforeAll(({ browser }) => collegeLogo(browser));

test("an application, from the phone to the decision", async ({ browser }) => {
  const email = "salma.osman@example.test"; // the demo data is new on every run
  const context = await open(browser, "phone", "light");
  const page = await context.newPage();
  const shot = (name: string) => page.screenshot({ path: file(name, "desk") });

  await page.goto("/apply?program=BIT");
  await settle(page);
  await page.getByLabel("البريد الإلكتروني").fill(email);
  await shot("apply-email");
  await page.getByRole("button", { name: "إرسال رمز التحقق" }).click();
  await page.getByLabel("رمز التحقق").fill(await lastCode(email));
  await page.getByLabel(/الاسم الكامل/).fill(NAME);
  await page.waitForTimeout(300);
  await shot("apply-code");
  await page.getByRole("button", { name: "متابعة", exact: true }).click();
  await page.getByRole("button", { name: /البرنامج الذي اخترته من الموقع/ }).waitFor();
  await settle(page);
  await shot("apply-program");
  await page.getByRole("button", { name: /البرنامج الذي اخترته من الموقع/ }).click();

  await page.getByLabel("الهاتف").fill("+249912345678");
  await fillDate(page, /^تاريخ الميلاد/, "2008-05-01");
  await choose(page.getByLabel(/^نوع الشهادة/), "سودانية");
  await page.getByLabel(/^النسبة المئوية/).fill("88.5");
  await page.getByLabel("المدرسة").fill("مدرسة الخرطوم الثانوية");
  await expect(page.getByText(/محفوظة على الخادم/)).toBeVisible({ timeout: 10_000 });
  await page.evaluate(() => scrollTo(0, 0));
  await page.waitForTimeout(300);
  await shot("apply-form");
  await page.screenshot({ path: file("apply-form-tall", "desk"), fullPage: true });
  await page.getByRole("button", { name: "التالي: المستندات" }).click();
  await settle(page);
  await shot("apply-documents-empty");
  const files = page.locator('input[type="file"]');
  for (const [i, name] of ["الشهادة الثانوية.pdf", "الرقم الوطني.pdf"].entries())
    await files.nth(i).setInputFiles({ name, mimeType: "application/pdf", buffer: PDF });
  await page.getByRole("button", { name: "التالي: المراجعة" }).waitFor();
  await page.waitForTimeout(600);
  await shot("apply-documents");
  await page.getByRole("button", { name: "التالي: المراجعة" }).click();
  await settle(page);
  await shot("apply-review");
  await page.getByRole("button", { name: "إرسال الطلب" }).click();
  await page.getByRole("heading", { name: /^وصل طلبك/ }).waitFor();
  await settle(page);
  await shot("apply-done");
  const reference = (await page.getByText(/^APP-\d{4}-\d+$/).textContent())!;
  await page.getByRole("button", { name: "متابعة طلبي" }).click();
  await page.waitForURL(/\/track/);
  await settle(page);
  await shot("track");

  // The office: the head registrar takes it through review to acceptance.
  for (const size of ["desk", "phone"] as const) {
    const staff = await open(browser, size);
    const desk = await staff.newPage();
    await signIn(desk, "head.registrar@demo.ecst.test");
    await desk.goto("/applications");
    await desk.getByLabel("الرقم المرجعي أو الاسم أو البريد").fill(reference);
    await settle(desk);
    await desk.screenshot({ path: file("office-applications", size) });
    await desk
      .getByRole("link", { name: new RegExp(NAME) })
      .first()
      .click();
    await desk.getByRole("heading", { name: NAME, level: 1 }).waitFor();
    await settle(desk);
    await desk.screenshot({ path: file("office-application", size) });
    if (size === "desk") {
      for (const step of ["بدء المراجعة", "مؤهل", "قبول"]) {
        const updated = desk.waitForResponse(
          (r) => r.url().endsWith("/transition") && r.request().method() === "POST",
        );
        await desk.locator("aside").getByRole("button", { name: step, exact: true }).click();
        if (step === "قبول") {
          await desk.getByRole("alertdialog").waitFor();
          await desk.waitForTimeout(400);
          await desk.screenshot({ path: file("office-accept", size) });
          await desk
            .getByRole("alertdialog")
            .getByRole("button", { name: "قبول", exact: true })
            .click();
        }
        await updated;
      }
      await desk.reload();
    }
    await settle(desk);
    await desk.screenshot({ path: file("office-accepted", size) });
    await staff.close();
  }

  await page.reload();
  await settle(page);
  await shot("track-accepted");
  await page.screenshot({ path: file("track-accepted-tall", "desk"), fullPage: true });
  await context.close();
});

test("without a connection, and the backups", async ({ browser }) => {
  const phone = await open(browser, "phone");
  const page = await phone.newPage();
  await signIn(page, "26-IT-0001");
  await attempt("offline", async () => {
    await phone.setOffline(true);
    await page.getByText(/جهازك غير متصل الآن/).waitFor({ timeout: 8000 });
    await page.waitForTimeout(500);
    await page.screenshot({ path: file("offline", "phone") });
  });
  await phone.close();

  for (const size of ["desk", "phone"] as const) {
    const context = await open(browser, size);
    const admin = await context.newPage();
    await signIn(admin, "admin@demo.ecst.test");
    await attempt("admin-backups", async () => {
      await admin.goto("/system/settings");
      await settle(admin);
      await admin
        .getByRole("heading", { name: /النسخ الاحتياطية/ })
        .first()
        .scrollIntoViewIfNeeded();
      await admin.evaluate(() => scrollBy(0, -90));
      await admin.waitForTimeout(400);
      await admin.screenshot({ path: file("admin-backups", size) });
    });
    await context.close();
  }
});
