// The portfolio boards: `portfolio.html?board=<name>`. Each one is a still made of the film's
// stills, rendered by `node film/portfolio.mjs`.
const OUT = "../Claude%20outputs/launch-film/";
const SHOTS = `${OUT}shots/`;
const LOGO = `${OUT}assets/college/logo-512.png`;
const COLLEGE = "كلية الإمارات للعلوم والتكنولوجيا";

const PHONE = { width: 426, height: 914 };
const WINDOW = { width: 1120, height: 746 };

const emblem = () =>
  `<div class="emblem"><img src="${LOGO}" alt="" onerror="this.onerror=null;this.src='../apps/portal/public/favicon.svg'"></div>`;

function phone(name, x, y, k) {
  return `<div class="phone" style="left:${x}px;top:${y}px;transform:scale(${k})">
    <div class="body"></div><div class="status"><span>9:41</span><i><u></u><b></b></i></div>
    <div class="screen"><div class="shot"><img src="${SHOTS}${name}.png" alt=""></div></div></div>`;
}

function desk(name, address, x, y, k) {
  return `<div class="window" style="left:${x}px;top:${y}px;transform:scale(${k})">
    <div class="bar"><i></i><i></i><i></i><span>${address}</span></div>
    <div class="screen"><div class="shot"><img src="${SHOTS}${name}.png" alt=""></div></div></div>`;
}

const PORTAL = "portal.eust.edu.sd";
const SITE = "eust.edu.sd";
const TOP = 268; // where the devices start, under the words
const ROOM = 1000 - TOP - 44;

/** Phones side by side, centred under the words; read from the right, like the words. */
function phones(names) {
  const k = ROOM / PHONE.height;
  const gap = 72;
  const width = names.length * PHONE.width * k + (names.length - 1) * gap;
  const start = (1600 - width) / 2;
  return names
    .map((name, i) => {
      const fromLeft = names.length - 1 - i;
      return phone(name, Math.round(start + fromLeft * (PHONE.width * k + gap)), TOP, k);
    })
    .join("");
}

/** A window with a phone in front of its left edge. */
function deskAndPhone(page, address, mobile) {
  const k = ROOM / WINDOW.height;
  const p = 0.72 * k * (WINDOW.height / PHONE.height) * 1.08;
  const overlap = 130;
  const width = WINDOW.width * k + PHONE.width * p - overlap;
  const start = (1600 - width) / 2;
  const phoneTop = TOP + ROOM - PHONE.height * p + 18;
  return (
    desk(page, address, Math.round(start + PHONE.width * p - overlap), TOP, k) +
    phone(mobile, Math.round(start), Math.round(phoneTop), p)
  );
}

function head(role, title, line) {
  return `<div class="head"><div class="role"><i></i><span>${role}</span></div>
    <h2>${title}</h2><p>${line}</p></div>
    <div class="mark">${emblem()}<span>${COLLEGE}</span></div>`;
}

const BOARDS = {
  "01-cover": () =>
    `<div class="cover">${emblem()}<div class="college">${COLLEGE}</div>
      <h1>منصة واحدة للكلية كلها</h1><div class="rule"></div>
      <p>موقع عام، وبوابة للطلاب والأساتذة، ولوحات للإدارة، على الهاتف والشاشة الكبيرة.</p></div>` +
    desk("dept-home", PORTAL, 80, 214, 0.75) +
    phone("today", 48, 372, 0.64),
  "02-student": () =>
    head(
      "الطالب",
      "يوم الطالب كله على هاتفه",
      "المحاضرات والواجبات والاختبارات والنتائج، في تطبيق يُثبَّت من المتصفح.",
    ) + phones(["today", "results", "exam-q1-answered"]),
  "03-teacher": () =>
    head(
      "الأستاذ",
      "موادّه وطلابه في مكان واحد",
      "ينشر المحاضرات والواجبات، ويبني الاختبارات، ويصحّح ويرصد الدرجات.",
    ) + deskAndPhone("teacher-course", PORTAL, "teacher-today-m"),
  "04-admissions": () =>
    head(
      "المتقدّم",
      "التقديم من الهاتف في دقائق",
      "يختار البرنامج ويرفع مستنداته ويتابع طلبه حتى القبول، دون أن ينشئ حسابًا.",
    ) + phones(["apply-form", "apply-documents", "track-accepted"]),
  "05-administration": () =>
    head(
      "الإدارة",
      "القبول والتسجيل والنتائج في لوحات واضحة",
      "لكل قسم ومكتب لوحته وصلاحياته: مراجعة الطلبات، وسجلات الطلاب، واستيراد النتائج، والتقارير.",
    ) + deskAndPhone("office-application", PORTAL, "dept-home-m"),
  "06-website": () =>
    head(
      "الموقع العام",
      "موقع الكلية يديره فريقها",
      "البرامج والأقسام والأخبار والفعاليات بالعربية والإنجليزية، تُحرَّر من لوحة المحتوى.",
    ) + deskAndPhone("site-home", SITE, "site-home-m"),
  "07-trust": () =>
    head(
      "الثقة",
      "صلاحيات دقيقة وسجلّ لكل تعديل",
      "دور محدد لكل موظف، وسجل تدقيق، ونسخ احتياطية، والتطبيق يعمل حين ينقطع الاتصال.",
    ) + deskAndPhone("admin-roles", PORTAL, "admin-audit-m"),
  "08-themes": () =>
    head(
      "المظهر",
      "ثلاثة مظاهر يختار منها كل مستخدم",
      "فاتح ودافئ وداكن، بتصميم واحد يتكيّف مع الهاتف والشاشة الكبيرة.",
    ) + phones(["today-light", "today", "today-dark"]),
};

const board = document.getElementById("board");
const name = new URLSearchParams(location.search).get("board") ?? "01-cover";
board.innerHTML = `<svg class="orbits" viewBox="0 0 700 700"><circle cx="350" cy="350" r="330"/>
  <ellipse cx="350" cy="350" rx="320" ry="120" transform="rotate(30 350 350)"/>
  <ellipse cx="350" cy="350" rx="320" ry="120" transform="rotate(-30 350 350)"/>
  <ellipse cx="350" cy="350" rx="320" ry="120" transform="rotate(90 350 350)"/></svg>
  <div class="glow"></div>${BOARDS[name]()}`;

window.portfolio = {
  boards: Object.keys(BOARDS),
  ready: Promise.all([
    document.fonts.ready,
    ...[...board.querySelectorAll("img")].map((img) => img.decode().catch(() => {})),
  ]),
};
