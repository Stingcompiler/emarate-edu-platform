// The launch film, chapter by chapter. Each chapter adds its elements to the stage and its
// moves to the timeline, starting at the second it is given, and returns the second it ends.
import { Timeline, make } from "./engine.js";

const OUT = "../Claude%20outputs/launch-film/";
const SHOTS = `${OUT}shots/`;
const params = new URLSearchParams(location.search);
// The vertical cut (1080×1920, for phones): the words above and a phone below. A page shot on
// the large screen is replaced by the same page shot on the phone (`name-m`).
const VERTICAL = params.has("vertical");
document.documentElement.classList.toggle("vertical", VERTICAL);
const stage = document.getElementById("stage");
const timeline = new Timeline();

/** The college's own logo when it is beside the stills, the built-in mark otherwise. */
const emblem = (parent, className = "") =>
  make(
    "div",
    `emblem a ${className}`,
    parent,
    `<img src="${OUT}assets/college/logo-512.png" alt="" onerror="this.onerror=null;this.src='../apps/portal/public/favicon.svg'">`,
  );

function backdrop() {
  const layer = make("div", "layer", stage);
  const orbits = make(
    "div",
    "a",
    layer,
    `<svg class="orbits" viewBox="0 0 700 700"><circle cx="350" cy="350" r="330"/>
     <ellipse cx="350" cy="350" rx="320" ry="120" transform="rotate(30 350 350)"/>
     <ellipse cx="350" cy="350" rx="320" ry="120" transform="rotate(-30 350 350)"/>
     <ellipse cx="350" cy="350" rx="320" ry="120" transform="rotate(90 350 350)"/></svg>`,
  );
  orbits.style.transformOrigin = "440px 520px";
  // One slow turn over the whole film: the backdrop is never quite still.
  timeline.add(orbits, "r", [
    [0, 0],
    [300, 75, "linear"],
  ]);
  make("div", "glow", layer);
}

function brandline(from, to) {
  const line = make("div", "brandline a", stage);
  emblem(line);
  make("span", "", line, "كلية الإمارات للعلوم والتكنولوجيا");
  timeline.show(line, from, to, { dy: 0 });
}

/** A full-screen card that opens a chapter. */
function chapterCard(at, { kicker, title, line }) {
  const card = make("div", "chapter", stage);
  const parts = [
    make("div", "kicker a", card, kicker),
    make("div", "title a", card, title),
    make("div", "rule a", card),
    make("div", "line a", card, line),
  ];
  parts.forEach((part, i) => timeline.show(part, at + 0.15 + i * 0.16, at + 2.9, { dy: 36 }));
  return at + 3;
}

/**
 * What a screen shows, one still after another. `shots`: [{ name, at, same?, pan?: [from, to,
 * px], tabs? }]; `k` turns page pixels into stage pixels. `taps`: [[at, x, y]] in page pixels.
 */
function stills(screen, to, shots, taps, k = 1) {
  shots.forEach((shot, index) => {
    const layer = make("div", "shot a", screen, `<img src="${SHOTS}${shot.name}.png" alt="">`);
    if (index === 0) layer.style.setProperty("--o", "1");
    else {
      // A page arriving: a short slide from the leading side, as the app itself does.
      timeline.add(layer, "o", [
        [shot.at, 0],
        [shot.at + 0.28, 1, "out"],
      ]);
      timeline.add(layer, "x", [
        [shot.at, shot.same ? 0 : -42],
        [shot.at + 0.42, 0, "out"],
      ]);
    }
    if (shot.pan) {
      const [start, end, distance] = shot.pan;
      timeline.add(layer, "y", [
        [start, 0],
        [end, -distance * k],
      ]);
    }
    if (shot.tabs) {
      // The docked tab bar stays put over a page that scrolls.
      const tabs = make("div", "tabs a", screen, `<img src="${SHOTS}tabs.png" alt="">`);
      const next = shots[index + 1]?.at ?? to;
      timeline.add(tabs, "o", [
        [shot.at, 0],
        [shot.at + 0.28, 1, "out"],
        [next + 0.3, 1],
        [next + 0.31, 0],
      ]);
    }
  });
  const marks = make("div", "", screen);
  marks.style.cssText = "position:absolute;inset:0";
  for (const [at, x, y] of taps) {
    const tap = make("div", "tap a", marks);
    tap.style.left = `${x * k}px`;
    tap.style.top = `${y * k}px`;
    timeline.add(tap, "o", [
      [at - 0.25, 0],
      [at - 0.05, 1, "out"],
      [at + 0.35, 0, "in"],
    ]);
    timeline.add(tap, "s", [
      [at - 0.25, 1.5],
      [at, 0.8, "out"],
      [at + 0.35, 1.25, "out"],
    ]);
  }
}

/** A device coming in at `from` and leaving at `to`. */
function arrive(device, from, to, scale) {
  timeline.add(device, "o", [
    [from, 0],
    [from + 0.5, 1, "out"],
    [to - 0.5, 1],
    [to, 0, "in"],
  ]);
  timeline.add(device, "y", [
    [from, 90],
    [from + 0.9, 0, "out"],
    [to - 0.5, 0],
    [to, 40, "in"],
  ]);
  timeline.add(device, "s", [
    [from, scale - 0.05],
    [from + 0.9, scale, "out"],
  ]);
}

function phone(from, to, shots, taps, parent = stage) {
  const device = make("div", "phone a", parent);
  make("div", "body", device);
  make("div", "status", device, "<span>9:41</span><i><u></u><b></b></i>");
  stills(make("div", "screen", device), to, shots, taps);
  arrive(device, from, to, VERTICAL ? 1.22 : 1.05);
  return device;
}

/** A browser window on a large screen; in the vertical cut, the same pages on the phone. */
function desk(from, to, shots, taps, address, parent = stage) {
  if (VERTICAL) {
    const onPhone = shots
      .filter((shot) => !shot.deskOnly)
      .map((shot) => ({
        ...shot,
        name: `${shot.name}-m`,
        pan: shot.pan && shot.panM ? [shot.pan[0], shot.pan[1], shot.panM] : undefined,
      }));
    return phone(from, to, onPhone, [], parent);
  }
  const device = make("div", "window a", parent);
  make("div", "bar", device, `<i></i><i></i><i></i><span>${address}</span>`);
  stills(make("div", "screen", device), to, shots, taps, 1120 / 1280);
  arrive(device, from, to, 1);
  return device;
}

/** The words beside the phone. `lines`: [{ at, until, title, text }]. */
function captions(from, to, role, lines) {
  const box = make("div", "captions", stage);
  const label = make("div", "role a", box, `<i></i><span>${role}</span>`);
  timeline.show(label, from + 0.3, to, { dy: 0 });
  const steps = make("div", "steps a", box);
  timeline.show(steps, from + 0.3, to, { dy: 0 });
  for (const line of lines) {
    const caption = make("div", line.narrow && !VERTICAL ? "caption narrow" : "caption", box);
    const title = make("h2", "a", caption, line.title);
    const text = make("p", "a", caption, line.text);
    timeline.show(title, line.at, line.until, { dy: 34 });
    timeline.show(text, line.at + 0.18, line.until, { dy: 34 });
    const step = make("b", "", make("span", "", steps));
    timeline.add(step, "p", [
      [line.at, 0],
      [line.until, 1, "linear"],
    ]);
  }
}

/**
 * A chapter: its card, then its parts one after another, each a device with its stills and the
 * words beside it. Seconds inside a part count from the part's start.
 */
function chapter(at, card, role, parts) {
  const start = chapterCard(at, card);
  const end = start + parts.reduce((sum, part) => sum + part.length, 0);
  brandline(start, end);
  const lines = [];
  let from = start;
  for (const part of parts) {
    const T = (seconds) => from + seconds;
    const shots = part.shots.map((shot) => ({
      ...shot,
      at: T(shot.at),
      pan: shot.pan && [T(shot.pan[0]), T(shot.pan[1]), shot.pan[2]],
    }));
    const taps = (part.taps ?? []).map(([second, x, y]) => [T(second), x, y]);
    if (part.kind === "desk") desk(from, T(part.length), shots, taps, part.address);
    else phone(from, T(part.length), shots, taps);
    for (const line of part.lines)
      lines.push({
        ...line,
        at: T(line.at),
        until: T(line.until),
        narrow: part.kind === "desk",
      });
    from = T(part.length);
  }
  captions(start, end, role, lines);
  return end;
}

const SITE = "eust.edu.sd";
const PORTAL = "portal.eust.edu.sd";

/** 15 s: the college, then the two faces of the platform, then the five people it serves. */
function opening(at) {
  const scene = make("div", "opening", stage);
  // 0–5: the logo and the name.
  const halos = [0, 1].map(() => make("div", "halo a", scene));
  halos.forEach((halo, i) => {
    timeline.add(halo, "s", [
      [at + 0.3 + i * 0.5, 0.9],
      [at + 3.2 + i * 0.5, 2.6, "out"],
    ]);
    timeline.add(halo, "o", [
      [at + 0.3 + i * 0.5, 0],
      [at + 0.7 + i * 0.5, 0.9, "out"],
      [at + 3.2 + i * 0.5, 0, "linear"],
    ]);
  });
  const logo = emblem(scene);
  timeline.add(logo, "o", [
    [at, 0],
    [at + 0.5, 1, "out"],
    [at + 4.4, 1],
    [at + 4.9, 0, "in"],
  ]);
  timeline.add(logo, "s", [
    [at, 0.4],
    [at + 0.9, 1, "back"],
    [at + 4.9, 1.04, "linear"],
  ]);
  const name = make("div", "college a", scene, "كلية الإمارات للعلوم والتكنولوجيا");
  timeline.show(name, at + 0.9, at + 4.8, { dy: 40 });
  const latin = make("div", "latin a", scene, "Emirates College for Science &amp; Technology");
  timeline.show(latin, at + 1.3, at + 4.8, { dy: 30 });

  // 5–10: the site on a large screen and the app on a phone.
  const one = make("div", "headline a", scene, "منصة واحدة للكلية كلها");
  timeline.show(one, at + 5.0, at + 9.8, { dy: 36 });
  const two = make(
    "div",
    "subline a",
    scene,
    "موقع للزوار والمتقدّمين، وبوابة للطلاب والأساتذة والإدارة",
  );
  timeline.show(two, at + 5.3, at + 9.8, { dy: 30 });
  const site = desk(at + 5.2, at + 10, [{ name: "site-home", at: at + 5.2 }], [], SITE, scene);
  const app = phone(at + 5.6, at + 10, [{ name: "today", at: at + 5.6 }], [], scene);
  // They come in from the two sides and end smaller than in a chapter.
  timeline.add(site, "x", [
    [at + 5.2, -260],
    [at + 6.2, 0, "out"],
  ]);
  timeline.add(site, "s", [
    [at + 5.2, 0.8],
    [at + 6.2, 0.86, "out"],
    [at + 10, 0.89, "linear"],
  ]);
  timeline.add(app, "x", [
    [at + 5.6, 260],
    [at + 6.6, 0, "out"],
  ]);
  timeline.add(app, "s", [
    [at + 5.6, 0.72],
    [at + 6.6, 0.8, "out"],
    [at + 10, 0.83, "linear"],
  ]);

  // 10–15: who it is for.
  const who = make("div", "headline a", scene, "لكل واحد تجربته");
  timeline.show(who, at + 10.1, at + 14.7, { dy: 36 });
  const row = make("div", "roles", scene);
  ROLES.forEach(([label, icon], i) => {
    const item = make(
      "div",
      "one a",
      row,
      `<div class="disc"><svg viewBox="0 0 48 48">${icon}</svg></div><div class="label">${label}</div>`,
    );
    timeline.show(item, at + 10.5 + i * 0.22, at + 14.7 - (4 - i) * 0.05, { dy: 50 });
    timeline.add(item, "s", [
      [at + 10.5 + i * 0.22, 0.8],
      [at + 11.1 + i * 0.22, 1, "back"],
    ]);
  });
  return at + 15;
}
// The five people of the film, drawn simply: a globe, a form, a cap, a board, a building.
const ROLES = [
  [
    "الزائر",
    '<circle cx="24" cy="24" r="17"/><ellipse cx="24" cy="24" rx="7.5" ry="17"/><path d="M7 24h34M10 14h28M10 34h28"/>',
  ],
  ["المتقدّم", '<path d="M13 6h15l8 8v28H13z"/><path d="M28 6v8h8M18 22h12M18 29h12M18 36h7"/>'],
  [
    "الطالب",
    '<path d="M4 19l20-9 20 9-20 9z"/><path d="M12 23.5V33c0 3 5.5 6 12 6s12-3 12-6v-9.5M44 19v11"/>',
  ],
  [
    "الأستاذ",
    '<rect x="6" y="8" width="36" height="24" rx="3"/><path d="M14 17h13M14 24h8M24 32v6M16 42l8-4 8 4"/>',
  ],
  [
    "الإدارة",
    '<path d="M9 42V10l15-5 15 5v32M4 42h40"/><path d="M17 17h4M27 17h4M17 25h4M27 25h4M21 42v-9h6v9"/>',
  ],
];

function visitor(at) {
  return chapter(
    at,
    { kicker: "تجربة الزائر", title: "الزائر", line: "يتعرّف على الكلية من أول زيارة" },
    "الزائر",
    [
      {
        kind: "desk",
        address: SITE,
        length: 15,
        shots: [
          { name: "site-home-tall", at: 0, pan: [1.2, 6.4, 1180], panM: 2400 },
          { name: "site-programs", at: 7.2 },
          { name: "site-program-tall", at: 9.8, pan: [11, 14.4, 480], panM: 1000 },
        ],
        taps: [[9.5, 1000, 584]],
        lines: [
          {
            at: 0.4,
            until: 7.2,
            title: "الكلية في موقع واحد",
            text: "برامجها وأقسامها وأخبارها، ومدخل لكل زائر: المتقدّم، والطالب، ووليّ الأمر.",
          },
          {
            at: 7.4,
            until: 15,
            title: "البرامج ورسومها بوضوح",
            text: "لكل برنامج صفحته: مدته وساعاته المعتمدة ورسومه السنوية، وأسئلة المتقدّم الشائعة.",
          },
        ],
      },
      {
        kind: "phone",
        length: 12,
        shots: [
          { name: "site-events-m", at: 0 },
          { name: "site-parents-tall-m", at: 3, pan: [3.9, 6.6, 700] },
          { name: "site-contact-m", at: 7 },
          { name: "site-home-en-m", at: 9.4 },
        ],
        lines: [
          {
            at: 0.3,
            until: 3,
            title: "فعاليات الكلية وأخبارها",
            text: "ما يجري في الكلية، ومواعيد فعالياتها.",
          },
          {
            at: 3.2,
            until: 7,
            title: "دليل لأولياء الأمور",
            text: "كم تكلّف الدراسة، وماذا تُدرّس الكلية، وكيف يُتابَع الطلب.",
          },
          {
            at: 7.2,
            until: 9.4,
            title: "استفسار يصل إلى الجهة المختصة",
            text: "ويتابع صاحبه الرد برقمه المرجعي، بلا حساب.",
          },
          {
            at: 9.6,
            until: 12,
            title: "بالعربية والإنجليزية",
            text: "الموقع كله باللغتين، ويناسب كل شاشة.",
          },
        ],
      },
    ],
  );
}

function applicant(at) {
  return chapter(
    at,
    { kicker: "تجربة المتقدّم", title: "المتقدّم", line: "يقدّم طلبه من هاتفه في دقائق" },
    "المتقدّم",
    [
      {
        kind: "phone",
        length: 27,
        shots: [
          { name: "apply-email", at: 0 },
          { name: "apply-code", at: 2.4, same: true },
          { name: "apply-program", at: 4.8 },
          { name: "apply-form-tall", at: 7.4, pan: [8.4, 11.8, 430] },
          { name: "apply-documents-empty", at: 12.4 },
          { name: "apply-documents", at: 14, same: true },
          { name: "apply-review", at: 16.4 },
          { name: "apply-done", at: 18.6 },
          { name: "track", at: 21.2 },
          { name: "track-accepted", at: 23.8, same: true },
        ],
        taps: [
          [2.1, 195, 436], // «إرسال رمز التحقق»
          [4.5, 195, 639], // «متابعة»
          [7.1, 195, 399], // the programme
          [13.7, 67, 340], // «رفع»
          [16.1, 161, 629], // «التالي: المراجعة»
          [20.9, 195, 579], // «متابعة طلبي»
        ],
        lines: [
          {
            at: 0.4,
            until: 7.4,
            title: "بلا حساب ولا زيارة",
            text: "رمز تحقق يصل إلى بريده، ثم يختار برنامجه من البرامج المفتوحة.",
          },
          {
            at: 7.6,
            until: 12.4,
            title: "استمارة قصيرة تُحفظ تلقائيًا",
            text: "ما يكتبه محفوظ، فيكمل لاحقًا من حيث توقّف.",
          },
          {
            at: 12.6,
            until: 18.6,
            title: "المستندات تُرفع من الهاتف",
            text: "صورة بالكاميرا أو ملف PDF، ثم مراجعة أخيرة قبل الإرسال.",
          },
          {
            at: 18.8,
            until: 23.8,
            title: "رقم مرجعي ومتابعة بلا حساب",
            text: "يتابع حالة طلبه خطوة بخطوة، ويردّ على استفسار المسجّل من الصفحة نفسها.",
          },
          {
            at: 24,
            until: 27,
            title: "ويصله القرار فور صدوره",
            text: "«مقبول»، ثم رقم النظام وحساب الطالب.",
          },
        ],
      },
    ],
  );
}

function student(at) {
  return chapter(at, { kicker: "تجربة الطالب", title: "الطالب", line: "كليته في جيبه" }, "الطالب", [
    {
      kind: "phone",
      length: 59.5,
      shots: [
        { name: "register", at: 0 },
        { name: "login", at: 3.2 },
        { name: "install", at: 4.6, same: true },
        { name: "login-filled", at: 8.4, same: true },
        { name: "today-tall", at: 10.6, pan: [12.2, 17.4, 640], tabs: true },
        { name: "courses", at: 18.2 },
        { name: "course", at: 20.8 },
        { name: "lecture", at: 23.4 },
        { name: "tasks", at: 26.2 },
        { name: "assignment", at: 28.8 },
        { name: "graded", at: 31.4 },
        { name: "exam-intro", at: 34.2 },
        { name: "exam-q1", at: 37 },
        { name: "exam-q1-answered", at: 39.4, same: true },
        { name: "results-tall", at: 42.2, pan: [43.8, 47.2, 145], tabs: true },
        { name: "announcements", at: 48.2 },
        { name: "live", at: 51 },
        { name: "today-light", at: 53.8 },
        { name: "today", at: 55.4, same: true },
        { name: "today-dark", at: 57, same: true },
      ],
      taps: [
        [2.9, 195, 631], // «متابعة»
        [7.9, 195, 755], // «تثبيت»
        [10.2, 195, 477], // «تسجيل الدخول»
        [17.9, 273, 814], // موادي
        [20.5, 195, 560], // a course
        [23.1, 261, 349], // a lecture
        [25.9, 195, 814], // المهام
        [28.5, 240, 215], // an assignment
        [36.7, 195, 775], // «ابدأ الاختبار»
        [39.2, 195, 307], // answer A
      ],
      lines: [
        {
          at: 0.4,
          until: 4.6,
          title: "حساب برقم النظام في دقيقة",
          text: "يكتب رقمه واسمه كما في سجل الكلية، فيصله رمز التأكيد ويبدأ.",
        },
        {
          at: 4.8,
          until: 10.6,
          title: "يثبّتها كتطبيق، بلا متجر",
          text: "نافذة واحدة عند الدخول: «تثبيت»، فتصير أيقونة على شاشة هاتفه.",
        },
        {
          at: 10.8,
          until: 18.2,
          title: "يومه الدراسي أمامه",
          text: "الاختبار المفتوح، ما يستحق اليوم وغدًا، ومواعيد الأسبوع.",
        },
        {
          at: 18.4,
          until: 26.2,
          title: "مواده ومحاضراتها، متى شاء",
          text: "كل مادة بمحاضراتها ومراجعها وإعلاناتها ودرجاته فيها.",
        },
        {
          at: 26.4,
          until: 34.2,
          title: "يسلّم واجبه ويرى درجته",
          text: "عدّاد للوقت المتبقي، رفع الملف من الهاتف، ثم الدرجة وملاحظة الأستاذ.",
        },
        {
          at: 34.4,
          until: 42.2,
          title: "اختبارات إلكترونية بمؤقّت",
          text: "الإجابات تُحفظ فورًا. وإن انقطع الاتصال يكمل من حيث توقّف.",
        },
        {
          at: 42.4,
          until: 48.2,
          title: "نتائجه ومعدّله وكشف درجاته",
          text: "المعدل الفصلي والتراكمي، وتقدّمه في الخطة، وكشف يُطبع PDF.",
        },
        {
          at: 48.4,
          until: 53.8,
          title: "إعلانات الكلية والبث المباشر",
          text: "إعلانات الكلية وقسمه ومواده، ورابط المحاضرة المباشرة في موعدها.",
        },
        {
          at: 54,
          until: 59.5,
          title: "فاتح أو دافئ أو داكن",
          text: "مريحة للعين في كل وقت، وتعمل مع الاتصال الضعيف.",
        },
      ],
    },
  ]);
}

function teacher(at) {
  return chapter(
    at,
    { kicker: "تجربة الأستاذ", title: "الأستاذ", line: "يدرّس ويتابع من مكان واحد" },
    "الأستاذ",
    [
      {
        kind: "desk",
        address: PORTAL,
        length: 27,
        shots: [
          { name: "teacher-today", at: 0 },
          { name: "teacher-courses", at: 3.2 },
          { name: "teacher-course", at: 5.8 },
          { name: "teacher-lecture-new", at: 8.2 },
          { name: "teacher-assignment-new", at: 11.6 },
          { name: "teacher-grading", at: 14.4 },
          { name: "teacher-submission", at: 17 },
          { name: "teacher-exam-edit", at: 20.4 },
          { name: "teacher-exam", at: 23.8 },
        ],
        lines: [
          {
            at: 0.4,
            until: 5.8,
            title: "يومه ومواده أمامه",
            text: "ما ينتظر التصحيح، والاختبار الجاري، وجدول اليوم.",
          },
          {
            at: 6,
            until: 11.6,
            title: "يرفع المحاضرة مرة، فيراها كل طلابه",
            text: "فيديو وملفات وروابط، تُنشر الآن أو تُحفظ مسودة.",
          },
          {
            at: 11.8,
            until: 20.4,
            title: "واجبات وتصحيح في شاشة واحدة",
            text: "يحدّد الموعد والدرجة، ثم يصحّح الحلول واحدًا بعد آخر مع ملاحظته.",
          },
          {
            at: 20.6,
            until: 27,
            title: "يبني الاختبار، والنظام يصحّح",
            text: "ستة أنواع من الأسئلة، الموضوعي منها يُصحَّح آليًا، ومراقبة أثناء الاختبار.",
          },
        ],
      },
      {
        kind: "phone",
        length: 10,
        shots: [
          { name: "teacher-live-new-m", at: 0 },
          { name: "teacher-notify-m", at: 3.4 },
          { name: "teacher-teaching-m", at: 6.6 },
        ],
        lines: [
          {
            at: 0.3,
            until: 6.6,
            title: "بث مباشر وإشعار بضغطة",
            text: "رابط Teams أو Meet أو Zoom لطلاب المادة، وإشعار يصل هواتفهم.",
          },
          {
            at: 6.8,
            until: 10,
            title: "ويرى أثر عمله",
            text: "مؤشراته في الفصل: رفع المحاضرات وزمن التصحيح.",
          },
        ],
      },
    ],
  );
}

function administration(at) {
  return chapter(
    at,
    { kicker: "الأقسام والإدارة", title: "الإدارة", line: "كل مكتب يرى ما يخصّه" },
    "الأقسام والإدارة",
    [
      {
        kind: "desk",
        address: PORTAL,
        length: 37,
        shots: [
          { name: "dept-home", at: 0 },
          { name: "dept-courses", at: 3 },
          { name: "dept-report", at: 5.4 },
          { name: "registrar-students", at: 8 },
          { name: "registrar-imports", at: 10.6 },
          { name: "registrar-home", at: 13.4 },
          { name: "office-applications", at: 15.6 },
          { name: "office-application", at: 17.6 },
          { name: "office-accept", at: 19.4, same: true, deskOnly: true },
          { name: "office-accepted", at: 20.6, same: true },
          { name: "results-home", at: 22.6 },
          { name: "results-import", at: 24.8 },
          { name: "affairs-home", at: 27 },
          { name: "admissions-report", at: 29.4 },
          { name: "sitedesk-site", at: 32 },
          { name: "sitedesk-media", at: 34.6 },
        ],
        lines: [
          {
            at: 0.4,
            until: 8,
            title: "رئيس القسم يتابع قسمه",
            text: "المواد وأساتذتها، وما يحتاج قراره، وتقرير القسم جاهز للطباعة.",
          },
          {
            at: 8.2,
            until: 13.4,
            title: "مئات الطلاب من ملف Excel واحد",
            text: "ثلاثة أعمدة تكفي: رقم النظام، والاسم، والبرنامج.",
          },
          {
            at: 13.6,
            until: 22.6,
            title: "القبول من الطلب إلى القرار",
            text: "مراجعة المستندات، ثم القرار، ثم تحويل المقبول إلى طالب برقم نظام.",
          },
          {
            at: 22.8,
            until: 29.4,
            title: "النتائج وشؤون الطلاب",
            text: "النتائج تُرفع من ملف وتُعتمد، وحالات الطلاب تُتابع حتى تُغلق.",
          },
          {
            at: 29.6,
            until: 37,
            title: "تقارير جاهزة، وموقع يُحدَّث من البوابة",
            text: "تقارير تُصدَّر PDF و CSV، وصفحات الموقع وأخباره تُحرَّر بلا مبرمج.",
          },
        ],
      },
    ],
  );
}

/** 15 s: four cards, each with a piece of the page it speaks of. */
function trust(at) {
  const end = at + 15;
  brandline(at, end - 0.4);
  const scene = make("div", "layer", stage);
  const title = make("div", "headline a", scene, "مبنية لتُؤتمن على بيانات الكلية");
  title.style.top = "150px";
  timeline.show(title, at + 0.2, end - 0.4, { dy: 36 });
  const row = make("div", "cards", scene);
  [
    // [still, heading, text, the still's width in the card and how far it is pulled left and up]
    ["admin-roles", "لكل دور صلاحياته", "كل مستخدم يرى ما يخصّ دوره وقسمه فقط.", [210, 60, 9]],
    ["admin-audit", "كل عملية مسجّلة", "من فعل ماذا ومتى، في سجل يُراجع ويُصدَّر.", [210, 60, 9]],
    ["admin-backups", "نسخ احتياطية يومية", "مشفّرة، داخل الخادم وخارجه.", [210, 60, 60]],
    [
      "offline-m",
      "تعمل مع الاتصال الضعيف",
      "ما يُكتب بلا اتصال يُحفظ ويُرسل عند عودته.",
      [100, 0, 0],
    ],
  ].forEach(([name, heading, text, [width, left, up]], i) => {
    const card = make(
      "div",
      "card a",
      row,
      `<div class="view"><img src="${SHOTS}${name}.png" alt="" style="width:${width}%;margin:-${up}% 0 0 -${left}%"></div><h3>${heading}</h3><p>${text}</p>`,
    );
    timeline.show(card, at + 1 + i * 2.6, end - 0.4 + i * 0.03, { dy: 60, fade: 0.6 });
    // The card being spoken of stands out; the ones before it settle back.
    timeline.add(card, "s", [
      [at + 1 + i * 2.6, 0.94],
      [at + 1.7 + i * 2.6, 1.04, "back"],
      [at + 3.4 + i * 2.6, 1.04],
      [at + 3.9 + i * 2.6, 1, "inOut"],
    ]);
  });
  return end;
}

/** 8 s: where to start. */
function closing(at) {
  const end = at + 8;
  const scene = make("div", "closing layer", stage);
  const logo = emblem(scene);
  timeline.show(logo, at + 0.1, end - 0.3, { dy: 30 });
  timeline.show(make("div", "headline a", scene, "ابدأ اليوم"), at + 0.4, end - 0.3, { dy: 40 });
  timeline.show(
    make("div", "subline a", scene, "وجّه كاميرا هاتفك إلى الرمز، أو اكتب العنوان"),
    at + 0.7,
    end - 0.3,
    { dy: 30 },
  );
  const doors = make("div", "doors", scene);
  [
    ["qr-site", "موقع الكلية", SITE, "للزوار والمتقدّمين"],
    ["qr-portal", "بوابة الكلية", PORTAL, "للطلاب والأساتذة والإدارة"],
  ].forEach(([code, label, address, who], i) =>
    timeline.show(
      make(
        "div",
        "door a",
        doors,
        `<div><b>${label}</b><span>${address}</span><small>${who}</small></div><img src="assets/${code}.png" alt="">`,
      ),
      at + 1.1 + i * 0.25,
      end - 0.3,
      { dy: 50 },
    ),
  );
  return end;
}

/** Sting Systems' logo as on its site, in parts so that it builds itself from second `at`. */
function stingMark(scene, at) {
  const mark = make(
    "div",
    "mark a",
    scene,
    `<svg viewBox="0 0 64 64" role="img" aria-label="ستينج سيستم">
      <rect class="plate" width="64" height="64" rx="15" fill="#0E7C86"/>
      <rect class="bar b1" x="45" y="31" width="6" height="9" rx="2" fill="#fff"/>
      <rect class="bar b2" x="36" y="25" width="6" height="15" rx="2" fill="#fff"/>
      <rect class="bar b3" x="27" y="18" width="6" height="22" rx="2" fill="#fff"/>
      <path class="hook" d="M51 40H25C16 40 12 47 16 52C19 56 26 56 30 53" fill="none" stroke="#fff" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>
      <rect class="dot" x="47" y="12" width="6" height="6" rx="1.5" fill="#8FE0E4"/></svg>`,
  );
  const part = (selector) => mark.querySelector(selector);
  timeline.add(part(".plate"), "s", [
    [at, 0],
    [at + 0.7, 1, "back"],
  ]);
  [".b1", ".b2", ".b3"].forEach((bar, i) =>
    timeline.add(part(bar), "g", [
      [at + 0.6 + i * 0.16, 0],
      [at + 1.05 + i * 0.16, 1, "back"],
    ]),
  );
  timeline.add(part(".hook"), "d", [
    [at + 1.2, 80],
    [at + 2.0, 0, "inOut"],
  ]);
  timeline.add(part(".dot"), "s", [
    [at + 1.9, 0],
    [at + 2.3, 1, "back"],
  ]);
  return mark;
}

/** The last scene: who built it. Sting Systems' own colours, logo and words (stingdev.pro). */
function credit(at) {
  const scene = make("div", "credit a", stage);
  timeline.add(scene, "w", [
    [at, 0],
    [at + 1.1, 1300, "inOut"],
  ]);
  const rings = [make("div", "ring a", scene), make("div", "ring two a", scene)];
  rings.forEach((ring, i) =>
    timeline.add(ring, "s", [
      [at, 0.7],
      [at + 14, 1.12 + i * 0.1, "linear"],
    ]),
  );
  const by = make("div", "by a", scene, "تصميم وتنفيذ");
  timeline.show(by, at + 0.9, at + 14.2, { dy: 20 });

  // The logo as on the site, in parts so that it builds itself.
  const mark = stingMark(scene, at + 1.0);
  // Then it rises to make room for the name.
  timeline.add(mark, "y", [
    [at + 3.5, 0],
    [at + 4.3, -190, "inOut"],
  ]);
  timeline.add(mark, "s", [
    [at + 3.5, 1],
    [at + 4.3, 0.72, "inOut"],
  ]);

  const name = make("div", "name a", scene, "ستينج <span>سيستم</span>");
  timeline.show(name, at + 4.0, at + 14.2, { dy: 40 });
  const slogan = make("div", "slogan a", scene, "نحوّل طريقة عملك إلى نظام واضح وسهل الاستخدام");
  timeline.show(slogan, at + 4.5, at + 14.2, { dy: 30 });

  const chips = make("div", "chips", scene);
  [
    "أنظمة المدارس",
    "منصات الجامعات",
    "التعليم الإلكتروني",
    "نقاط البيع",
    "المطاعم",
    "الصيدليات",
  ].forEach((label, i) =>
    timeline.show(make("span", "a", chips, label), at + 5.3 + i * 0.14, at + 8.6 + i * 0.05, {
      dy: 22,
    }),
  );
  const promises = make("div", "promises", scene);
  ["الكود وقاعدة البيانات ملكك", "رد خلال يوم عمل", "تدريب ودعم بعد التسليم"].forEach((label, i) =>
    timeline.show(make("span", "a", promises, label), at + 9.0 + i * 0.2, at + 14.2, { dy: 22 }),
  );
  const contact = make("div", "contact", scene);
  const code = make("img", "a", contact);
  code.src = "assets/qr-sting.png";
  timeline.show(code, at + 10.0, at + 14.2, { dy: 22 });
  timeline.show(make("span", "a", contact, "stingdev.pro"), at + 10.2, at + 14.2, { dy: 22 });
  timeline.show(
    make("span", "wa a", contact, "+249 902 929 451<small>واتساب</small>"),
    at + 10.4,
    at + 14.2,
    { dy: 22 },
  );
  // The whole card fades to end the film.
  timeline.add(scene, "o", [
    [at + 14.3, 1],
    [at + 15, 0, "in"],
  ]);
  return at + 15;
}

/** The same signature in 4.5 s, to end a short clip. */
function creditShort(at) {
  const end = at + 4.5;
  const scene = make("div", "credit short a", stage);
  timeline.add(scene, "w", [
    [at, 0],
    [at + 0.8, VERTICAL ? 2300 : 1300, "inOut"],
  ]);
  timeline.show(make("div", "by a", scene, "تصميم وتنفيذ"), at + 0.5, end, { dy: 20, out: 0.01 });
  const mark = stingMark(scene, at + 0.5);
  mark.style.setProperty("--y", VERTICAL ? "-140" : "-150");
  mark.style.setProperty("--s", "0.8");
  timeline.show(make("div", "name a", scene, "ستينج <span>سيستم</span>"), at + 1.5, end, {
    dy: 40,
    out: 0.01,
  });
  timeline.show(
    make("div", "slogan a", scene, "نحوّل طريقة عملك إلى نظام واضح وسهل الاستخدام"),
    at + 1.9,
    end,
    { dy: 30, out: 0.01 },
  );
  const contact = make("div", "contact", scene);
  timeline.show(make("span", "a", contact, "stingdev.pro"), at + 2.3, end, { dy: 22, out: 0.01 });
  timeline.show(
    make("span", "wa a", contact, "+249 902 929 451<small>واتساب</small>"),
    at + 2.5,
    end,
    { dy: 22, out: 0.01 },
  );
  timeline.add(scene, "o", [
    [end - 0.4, 1],
    [end, 0, "in"],
  ]);
  return end;
}

const CHAPTERS = {
  opening,
  visitor,
  applicant,
  student,
  teacher,
  administration,
  trust,
  closing,
  credit,
  creditShort,
};
// The film is every chapter but the short signature, which ends the vertical clips.
const FILM = Object.keys(CHAPTERS).filter((name) => name !== "creditShort");
const wanted = params.get("chapters")?.split(",") ?? FILM;

backdrop();
let cursor = 0;
for (const name of wanted) cursor = CHAPTERS[name](cursor);

window.film = {
  duration: cursor,
  seek: (t) => timeline.seek(t),
  ready: Promise.all([
    document.fonts.ready,
    ...[...document.images].map((image) => image.decode().catch(() => {})),
  ]),
};
timeline.seek(0);

// Preview: plays in real time with a scrubber. The renderer opens the page with ?render.
if (!params.has("render")) {
  const [width, height] = VERTICAL ? [1080, 1920] : [1920, 1080];
  const fit = () => {
    stage.style.transform = `scale(${Math.min(innerWidth / width, (innerHeight - 44) / height)})`;
  };
  fit();
  addEventListener("resize", fit);
  const bar = make("div", "", document.body);
  bar.id = "bar";
  const button = make("button", "", bar, "⏯");
  const range = make("input", "", bar);
  Object.assign(range, { type: "range", min: 0, max: cursor, step: 0.01, value: 0 });
  const clock = make("span", "", bar, "0.0");
  let playing = true;
  let last = performance.now();
  button.onclick = () => (playing = !playing);
  range.oninput = () => (playing = false);
  const tick = (now) => {
    if (playing) range.value = String((Number(range.value) + (now - last) / 1000) % cursor);
    last = now;
    timeline.seek(Number(range.value));
    clock.textContent = `${Number(range.value).toFixed(1)} / ${cursor.toFixed(1)}`;
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}
