import AxeBuilder from "@axe-core/playwright";
import { type Page, expect, test } from "@playwright/test";

// The public site (docs/02 §6): every page reachable from /ar/ and /en/ loads, links nowhere
// broken, fits the screen, is accessible (WCAG AA) and carries its SEO basics.
const SITE = process.env.E2E_SITE_URL ?? "http://localhost:4322";

// Departments other specs create (department-page.spec: QAP, QAD) are linked from the site as
// soon as they exist, but the Astro dev server knows only the pages that existed when it
// started: crawled after them, they answer 404 (review 2026-11-15, R112). Not the site's pages.
const madeByTests = (path: string) => /\/departments\/QA[PD]\//i.test(path);

test("every public page loads, fits, is accessible and has its SEO basics", async ({
  page,
  isMobile,
}) => {
  test.setTimeout(600_000);
  const problems: string[] = [];
  let current = "";
  page.on("pageerror", (e) => problems.push(`${current}: script error ${e.message}`));

  const queue = ["/ar/", "/en/"];
  const seen = new Set<string>();
  while (queue.length) {
    const path = queue.shift()!;
    if (seen.has(path)) continue;
    seen.add(path);
    current = path;
    const response = await page.goto(SITE + path, { waitUntil: "networkidle" });
    if (!response || response.status() >= 400) {
      problems.push(`${path}: HTTP ${response?.status()}`);
      continue;
    }
    const info = await page.evaluate(() => ({
      overflow: document.documentElement.scrollWidth - window.innerWidth,
      title: document.title,
      description: document.querySelector('meta[name="description"]')?.getAttribute("content"),
      h1: document.querySelectorAll("h1").length,
      lang: document.documentElement.lang,
      canonical: document.querySelector('link[rel="canonical"]')?.getAttribute("href"),
      imagesWithoutAlt: document.querySelectorAll("img:not([alt])").length,
      // Pages only: files such as an event's .ics are downloads, checked on their own.
      links: [...document.querySelectorAll("a[href^='/']:not([download])")].map((a) =>
        a.getAttribute("href")!,
      ),
      // Large screens: every block of <main> spans the header's container (no phone-width
      // column floating in the middle of a wide screen — owner rule, skill responsive-page).
      narrow: (() => {
        const header = document.querySelector("header > div")!.getBoundingClientRect().width;
        return [...document.querySelectorAll("main > *")]
          .map((el) => el.getBoundingClientRect().width)
          .filter((w) => w > 0 && w < header * 0.9)
          .map(Math.round);
      })(),
    }));
    if (info.overflow > 0) problems.push(`${path}: overflows sideways by ${info.overflow}px`);
    if (!isMobile && info.narrow.length)
      problems.push(
        `${path}: content narrower than the header on a wide screen (${info.narrow}px)`,
      );
    if (!info.title) problems.push(`${path}: no <title>`);
    if (!info.description) problems.push(`${path}: no meta description`);
    if (info.h1 !== 1) problems.push(`${path}: ${info.h1} h1 elements`);
    if (!info.lang) problems.push(`${path}: no lang`);
    if (!info.canonical) problems.push(`${path}: no canonical link`);
    if (info.imagesWithoutAlt)
      problems.push(`${path}: ${info.imagesWithoutAlt} images without alt`);
    const { violations } = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21aa"])
      .exclude("astro-dev-toolbar")
      .analyze();
    for (const v of violations)
      if (v.impact === "serious" || v.impact === "critical")
        problems.push(`${path}: ${v.id} — ${v.nodes.map((n) => n.target.join(" ")).join(" | ")}`);
    for (const href of info.links) {
      const clean = href.split("#")[0];
      if (clean && !clean.startsWith("//") && !seen.has(clean) && !madeByTests(clean))
        queue.push(clean);
    }
  }
  expect(seen.size).toBeGreaterThan(20);
  expect(problems, problems.join("\n")).toEqual([]);
});

test("the programme page keeps «apply to this programme» in reach", async ({ page, isMobile }) => {
  await page.goto(`${SITE}/ar/programs/BIT/`);
  const bar = page.locator("[data-apply-bar]").getByRole("link", { name: "قدّم لهذا البرنامج" });
  const card = page
    .getByRole("region", { name: "أساسيات المتقدم" })
    .getByRole("link", { name: "قدّم لهذا البرنامج" });
  await expect(card).toHaveAttribute("href", /\/apply\?program=BIT$/);
  await page.mouse.wheel(0, 3000); // scrolled past the page header's button
  if (isMobile) {
    await expect(bar).toBeInViewport();
    await expect(bar).toHaveAttribute("href", /\/apply\?program=BIT$/);
  } else {
    await expect(bar).toBeHidden();
    await expect(card).toBeInViewport(); // the side card is sticky on large screens
  }
});

test("a plan that does not add up to the credit hours says it is partial", async ({ page }) => {
  // Demo data: BIT lists 18 of its 132 hours (design review U03).
  await page.goto(`${SITE}/ar/programs/BIT/`);
  await expect(page.getByText("الخطة المعروضة جزئية")).toBeVisible();
  await expect(page.getByText(/من 132 ساعة معتمدة/)).toBeVisible();
});

test("the home picture and the logo are served resized, in modern formats (design review B6)", async ({
  request,
}) => {
  const html = await (await request.get(`${SITE}/ar/`)).text();
  test.skip(!html.includes("<picture"), "this run's home page has no picture");
  // AVIF and WebP at each width the page offers; the small one is far below the original's weight.
  for (const [path, type] of [
    ["/img/hero-480.avif", "image/avif"],
    ["/img/hero-960.avif", "image/avif"],
    ["/img/hero-480.webp", "image/webp"],
    ["/img/hero-1440.webp", "image/webp"],
  ]) {
    const response = await request.get(SITE + path);
    expect(response.status(), path).toBe(200);
    expect(response.headers()["content-type"], path).toBe(type);
  }
  expect((await (await request.get(`${SITE}/img/hero-480.webp`)).body()).length).toBeLessThan(
    120 * 1024,
  );
  expect(html).toMatch(/<source type="image\/avif" srcset="[^"]*hero-480\.avif 480w/);
  // The logo is served at the size it is shown, never the 800-pixel original.
  if (html.includes("/site-logo.webp")) {
    const logo = await request.get(`${SITE}/site-logo.webp`);
    expect(logo.headers()["content-type"]).toBe("image/webp");
    expect((await logo.body()).length).toBeLessThan(15 * 1024);
  }
});

test("the public site has one filled action, in the accent colour, and no filled blue button (design review B4)", async ({
  page,
}) => {
  const filled = async (path: string) =>
    page.evaluate(() => {
      const colour = (token: string) => {
        const probe = document.createElement("i");
        probe.style.background = `var(${token})`;
        document.body.append(probe);
        const value = getComputedStyle(probe).backgroundColor;
        probe.remove();
        return value;
      };
      const primary = colour("--primary");
      const accent = colour("--accent");
      const clear = "rgba(0, 0, 0, 0)";
      if (primary === clear || accent === clear) throw new Error("theme colour tokens not found");
      const paint = (el: Element) => getComputedStyle(el).backgroundColor;
      const buttons = [...document.querySelectorAll("a, button")].filter(
        (el) => (el as HTMLElement).offsetParent !== null,
      );
      const hero = document.querySelector("main section, section");
      return {
        blue: buttons.filter((el) => paint(el) === primary).map((el) => el.textContent?.trim()),
        heroAccent: hero
          ? [...hero.querySelectorAll("a")].filter((el) => paint(el) === accent).length
          : -1,
      };
    });
  for (const path of [
    "/ar/",
    "/en/",
    "/ar/programs/BIT/",
    "/ar/admissions/",
    "/ar/contact/",
    "/ar/missing-page/",
  ]) {
    await page.goto(SITE + path, { waitUntil: "domcontentloaded" });
    const { blue } = await filled(path);
    expect(blue, `filled blue buttons on ${path}`).toEqual([]);
  }
  await page.goto(`${SITE}/ar/`, { waitUntil: "domcontentloaded" });
  // The hero: exactly one filled button, «قدّم الآن» (the demo has open intakes).
  expect((await filled("/ar/")).heroAccent).toBe(1);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("قدّم من هاتفك");
});

test("search engines get a dated sitemap and a site-hosted icon", async ({ request }) => {
  const sitemap = await (await request.get(`${SITE}/sitemap.xml`)).text();
  expect(sitemap).toContain("<loc>");
  expect(sitemap).toMatch(/<lastmod>\d{4}-\d{2}-\d{2}<\/lastmod>/);
  expect(sitemap).toContain('hreflang="en"');
  const icon = await request.get(`${SITE}/site-icon.png`);
  expect(icon.status()).toBe(200);
  expect(icon.headers()["content-type"]).toBe("image/png");
  expect((await icon.body()).subarray(1, 4).toString()).toBe("PNG");
  // The page head points at it, and the home says what the college offers, not only its name.
  const html = await (await request.get(`${SITE}/ar/`)).text();
  expect(html).toContain('href="/site-icon.png"');
  expect(html).toMatch(/<title>[^<]*—[^<]*<\/title>/);
});

test("the programme page states its fees, and the fees page lists every programme", async ({
  page,
}) => {
  // The demo data sets yearly fees (seed_demo); the college enters its own.
  await page.goto(`${SITE}/ar/programs/BIT/`);
  const facts = page.getByRole("region", { name: "أساسيات المتقدم" });
  await expect(facts).toContainText("الرسوم السنوية");
  await expect(facts).toContainText("جنيه");
  await expect(page.getByRole("heading", { name: "ماذا ستتعلم" })).toBeVisible();
  await page.goto(`${SITE}/ar/admissions/fees/`);
  const table = page.getByRole("region", { name: "الرسوم السنوية لكل برنامج" });
  await expect(table.getByRole("link", { name: "بكالوريوس تقنية المعلومات" })).toBeVisible();
});

test("the programme finder narrows by name, spelling-tolerant, and by department", async ({
  page,
}) => {
  await page.goto(`${SITE}/ar/programs/`);
  const rows = page.locator("[data-degree]:visible");
  const total = await rows.count();
  const counted = page.locator("[data-result-count]");
  // «ادارة» without the hamza still finds «إدارة الأعمال»; the count follows.
  await page.getByRole("searchbox").fill("ادارة الاعمال");
  await expect(rows.first()).toBeVisible();
  expect(await rows.count()).toBeLessThan(total);
  for (const text of await rows.allTextContents()) expect(text).toContain("الأعمال");
  await expect(counted).not.toContainText(String(total));
  await page.getByRole("searchbox").fill("");
  // Phones fold the filters behind «تصفية» (UX review 2026-11-04); the first programme is on
  // the first screen.
  const toggle = page.getByRole("button", { name: /^تصفية/ });
  if (await toggle.isVisible()) {
    const first = await rows.first().boundingBox();
    expect(first!.y).toBeLessThan(page.viewportSize()!.height);
    await toggle.click();
  }
  await page.getByLabel("القسم").selectOption({ label: "الهندسة" });
  await expect(rows.first()).toBeVisible();
  for (const text of await page.locator("[data-group]:visible h2").allTextContents())
    expect(text).toContain("الهندسة");
  await expect(toggle.or(page.getByRole("button", { name: "مسح التصفية" })).first()).toBeVisible();
  await page.getByRole("searchbox").fill("لا يوجد برنامج بهذا الاسم");
  await expect(page.getByText("لا برامج تطابق بحثك.")).toBeVisible();
  await page.getByRole("button", { name: "عرض كل البرامج" }).click();
  await expect(rows).toHaveCount(total);
});

test("WhatsApp is one tap away, and parents have their own page", async ({ page }) => {
  // The demo sets a (fake) WhatsApp number and office hours (seed_demo).
  await page.goto(`${SITE}/ar/`);
  // The chat opens with a first message naming the page the visitor asks from.
  const float = page.getByRole("link", { name: "اسألنا على واتساب" });
  await expect(float).toHaveAttribute("href", /^https:\/\/wa\.me\/\d+\?text=/);
  expect(decodeURIComponent((await float.getAttribute("href")) ?? "")).toContain(
    "مرحبًا، أستفسر عن:",
  );
  await page.getByRole("link", { name: "دليل وليّ الأمر" }).click();
  // The guide is an official page the site manager writes and publishes (owner, 2026-11-30):
  // its title and text (the demo's sample) show, and the fees still come from the programmes.
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("دليل وليّ الأمر");
  await expect(page.getByRole("heading", { name: "من يرعى الطلاب؟" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "كم تكلف الدراسة؟" })).toBeVisible();
  await page.goto(`${SITE}/ar/contact/`);
  await expect(page.getByText("ساعات العمل:")).toBeVisible();
  // The contact page shows WhatsApp in its quick row, so no floating button there.
  await expect(page.locator("[data-whatsapp-float]")).toHaveCount(0);
});

test("an event can be added to a calendar, with directions to the college", async ({
  page,
  request,
}) => {
  await page.goto(`${SITE}/ar/events/open-day/`);
  const add = page.getByRole("link", { name: "أضف إلى التقويم" });
  await expect(add).toHaveAttribute("href", "/events/open-day.ics");
  const ics = await request.get(`${SITE}/events/open-day.ics`);
  expect(ics.ok()).toBe(true);
  expect(ics.headers()["content-type"]).toContain("text/calendar");
  const body = await ics.text();
  expect(body).toContain("BEGIN:VEVENT");
  expect(body).toMatch(/DTSTART:\d{8}T\d{6}Z/);
  expect(body).toContain("SUMMARY:يوم التعريف بالكلية");
  await expect(page.getByRole("link", { name: "الاتجاهات إلى الكلية" })).toBeVisible();
});

test("English pages mark Arabic-only content, and every trail is structured data", async ({
  page,
}) => {
  // The demo's official pages are written in Arabic only.
  await page.goto(`${SITE}/en/about/dean/`);
  await expect(page.getByText("Available in Arabic for now.")).toBeVisible();
  await expect(
    page.locator('main [lang="ar"][dir="rtl"], [lang="ar"][dir="rtl"]').first(),
  ).toBeAttached();
  await page.goto(`${SITE}/ar/programs/BIT/`);
  const trail = page.getByRole("navigation", { name: "مسار الصفحة" });
  await expect(trail.locator('[aria-current="page"]')).toHaveText("بكالوريوس تقنية المعلومات");
  const lds = await page.locator('script[type="application/ld+json"]').allTextContents();
  const crumbs = lds.map((t) => JSON.parse(t)).find((d) => d["@type"] === "BreadcrumbList");
  expect(crumbs.itemListElement.map((i: { name: string }) => i.name)).toEqual([
    "الرئيسية",
    "البرامج",
    "تقنية المعلومات",
    "بكالوريوس تقنية المعلومات",
  ]);
});

test("a department page shows the members who chose to appear, and its own news", async ({
  page,
}) => {
  // The demo's IT head and a teacher turned their public profile on; the head posted news.
  await page.goto(`${SITE}/ar/departments/IT/`);
  const faculty = page.getByRole("region", { name: "الكوادر" });
  await expect(faculty.getByText("د. مصطفى الأمين")).toBeVisible();
  await expect(faculty.getByText("رئيس القسم")).toBeVisible();
  const news = page.getByRole("region", { name: "أخبار القسم" });
  await expect(news.getByRole("heading", { name: "(مثال) افتتاح معمل الشبكات" })).toBeVisible();
  // Another department has neither yet, so neither section shows.
  await page.goto(`${SITE}/ar/departments/BA/`);
  await expect(page.getByRole("region", { name: "الكوادر" })).toHaveCount(0);
});

test("the home page shows «الكوادر», and a card opens the member's page", async ({ page }) => {
  // Owner, 2026-10-30: members who chose to appear, as cards; each has its own page.
  await page.goto(`${SITE}/ar/`);
  const section = page.getByRole("region", { name: "الكوادر" });
  const card = section.getByRole("link", { name: /د\. مصطفى الأمين/ });
  await expect(card).toBeVisible();
  await card.click();
  await expect(page).toHaveURL(/\/ar\/staff\/[0-9a-f-]+\/$/);
  await expect(page.getByRole("heading", { level: 1, name: "د. مصطفى الأمين" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "المؤهلات العلمية" })).toBeVisible();
  await expect(page.getByRole("link", { name: "تقنية المعلومات" }).first()).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

// The widest gap between the controls of the phone's top bar: «outside» the open menu, not a
// link (the bar holds the logo, the sign-in link, «apply» and the menu button).
async function emptyTopBarX(page: Page): Promise<number> {
  return page.evaluate(() => {
    const boxes = [...document.querySelectorAll("header a, header summary, header button")]
      .map((el) => el.getBoundingClientRect())
      .filter((r) => r.top < 64 && r.width > 0 && r.height > 0)
      .sort((a, b) => a.left - b.left);
    let best = { width: 0, x: 8 };
    let edge = 0;
    for (const r of [...boxes, { left: innerWidth, right: innerWidth }]) {
      if (r.left - edge > best.width)
        best = { width: r.left - edge, x: edge + (r.left - edge) / 2 };
      edge = Math.max(edge, r.right);
    }
    return best.x;
  });
}

test("the site menus come from the CMS and behave like menus", async ({ page, isMobile }) => {
  await page.goto(`${SITE}/ar/`);
  const header = page.locator("header");
  // Default menus (content migration 0002) link the official pages once published (the demo
  // publishes them; the crawl above proves no menu link is a 404).
  await expect(header.locator('a[href="/ar/about/dean/"]').first()).toBeAttached();
  const toggle = isMobile
    ? header.getByLabel("القائمة")
    : header.locator("nav summary", { hasText: "الأكاديمية" });
  await toggle.click();
  const calendar = header.getByRole("link", { name: "التقويم الأكاديمي" });
  // On phones the groups are folded (review U05): every title shows, a tap opens one.
  // The phone menu's folded groups (the desktop dropdowns have no nested <details>).
  const group = (name: string) =>
    header.locator("details[data-menu] details > summary", { hasText: name });
  if (isMobile) {
    await expect(group("القبول")).toBeVisible();
    await expect(calendar).toBeHidden();
    await group("الأكاديمية").click();
    // The floating WhatsApp button steps aside while the menu is open.
    await expect(page.locator("[data-whatsapp-float]")).toBeAttached();
    await expect(page.locator("[data-whatsapp-float]")).toBeHidden();
  }
  await expect(calendar).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(calendar).toBeHidden();
  await toggle.click();
  // A tap outside closes it (on the phone the panel fills the screen: tap the empty top bar).
  if (isMobile) await page.mouse.click(await emptyTopBarX(page), 32);
  else await page.mouse.click(8, page.viewportSize()!.height - 8);
  await expect(calendar).toBeHidden();
  if (isMobile) {
    await toggle.click();
    // The open menu carries «apply» too (the top bar has its own button while an intake is open).
    await expect(header.getByRole("group").getByRole("link", { name: "قدّم الآن" })).toBeVisible();
  }
  const footer = page.locator("footer");
  await expect(footer.getByRole("link", { name: "اللوائح" })).toBeVisible();
  await expect(footer.getByRole("link", { name: "سياسة الخصوصية" })).toHaveAttribute(
    "href",
    "/ar/privacy/",
  );
});

test("motion never leaves content hidden, and «reduce motion» turns it off", async ({ page }) => {
  for (const path of ["/ar/", "/ar/admissions/", "/ar/news/", "/en/"]) {
    await page.goto(SITE + path);
    // Scroll through the page so every scroll-triggered element makes its entrance.
    for (let y = 0; y < 6000; y += 500) {
      await page.mouse.wheel(0, 500);
      await page.waitForTimeout(80);
    }
    await page.waitForTimeout(1200);
    const hidden = await page.evaluate(() =>
      [...document.querySelectorAll<HTMLElement>("[data-reveal], [data-count], .motion-lines span")]
        .filter(
          (el) => el.classList.contains("is-pending") || Number(getComputedStyle(el).opacity) < 1,
        )
        .map((el) => el.outerHTML.slice(0, 80)),
    );
    expect(hidden, `${path}: ${hidden.join("\n")}`).toEqual([]);
    // Counted figures end on their real value.
    const counts = await page.evaluate(() =>
      [...document.querySelectorAll<HTMLElement>("[data-count]")].map((el) => [
        el.dataset.count,
        el.textContent!.trim(),
      ]),
    );
    for (const [target, text] of counts)
      expect(text, path).toBe(Number(target).toLocaleString(path.startsWith("/ar") ? "ar" : "en"));
  }
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto(`${SITE}/ar/admissions/`);
  expect(await page.locator(".is-pending").count()).toBe(0);
  const anim = await page.evaluate(() =>
    [...document.querySelectorAll<HTMLElement>(".motion-lines span, [data-reveal]")].some(
      (el) => parseFloat(getComputedStyle(el).animationDuration) > 0.01,
    ),
  );
  expect(anim).toBe(false);
});

test("on a phone every control in the site header and menu is at least 44 px (design review B9)", async ({
  page,
  isMobile,
}) => {
  test.skip(!isMobile, "the touch targets are a phone matter");
  await page.goto(`${SITE}/ar/`, { waitUntil: "domcontentloaded" });
  // What Playwright itself would tap: visible, with a box, in the header (the open menu included).
  const small = async () => {
    const found: string[] = [];
    for (const el of await page.locator("header a, header summary, header button").all()) {
      if (!(await el.isVisible())) continue;
      const box = await el.boundingBox();
      if (box && (box.height < 43.5 || box.width < 43.5)) {
        const name = (
          (await el.textContent()) ||
          (await el.getAttribute("aria-label")) ||
          ""
        ).trim();
        found.push(`${name.slice(0, 30)} ${Math.round(box.width)}x${Math.round(box.height)}`);
      }
    }
    return found;
  };
  expect(await small(), "header controls under 44 px").toEqual([]);
  await page.getByLabel("القائمة").click();
  await page.waitForTimeout(400);
  expect(await small(), "menu controls under 44 px").toEqual([]);
});

// Owner, 2026-11-13: coordination is by programme. Its page names who leads it — its own head,
// or the manager of the department that holds it — only someone who agreed to appear. In the
// demo the IT bachelor's own head has not; the department's manager has.
test("a programme's page names who leads it", async ({ page }) => {
  await page.goto(`${SITE}/ar/programs/BIT/`);
  const header = page.locator("main").first();
  await expect(header).toContainText("د. مصطفى الأمين");
  await expect(header).toContainText("رئيس القسم");
  await expect(header).not.toContainText("د. إيمان عثمان");
});
