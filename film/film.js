// The launch film, chapter by chapter. Each chapter adds its elements to the stage and its
// moves to the timeline, starting at the second it is given, and returns the second it ends.
import { Timeline, make } from "./engine.js";

const SHOTS = "../Claude%20outputs/launch-film/shots/";
const stage = document.getElementById("stage");
const timeline = new Timeline();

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
    [240, 60, "linear"],
  ]);
  make("div", "glow", layer);
}

function brandline(from, to) {
  const line = make(
    "div",
    "brandline a",
    stage,
    `<img src="../apps/portal/public/favicon.svg" alt=""><span>كلية الإمارات للعلوم والتكنولوجيا</span>`,
  );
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

/** The phone and what it shows. `shots`: [{ name, at, tall?, pan?: [from, to, px], tabs? }]. */
function phone(from, to, shots, taps) {
  const device = make("div", "phone a", stage);
  make("div", "body", device);
  make("div", "status", device, "<span>9:41</span><i><u></u><b></b></i>");
  const screen = make("div", "screen", device);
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
        [end, -distance],
      ]);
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
    tap.style.left = `${x}px`;
    tap.style.top = `${y}px`;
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
    [from, 1.0],
    [from + 0.9, 1.05, "out"],
  ]);
}

/** The words beside the phone. `lines`: [{ at, until, title, text }]. */
function captions(from, to, role, lines) {
  const box = make("div", "captions", stage);
  const label = make("div", "role a", box, `<i></i><span>${role}</span>`);
  timeline.show(label, from + 0.3, to, { dy: 0 });
  const steps = make("div", "steps a", box);
  timeline.show(steps, from + 0.3, to, { dy: 0 });
  for (const line of lines) {
    const caption = make("div", "caption", box);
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

function student(at) {
  let t = chapterCard(at, { kicker: "تجربة الطالب", title: "الطالب", line: "كليته في جيبه" });
  const end = t + 59.5;
  brandline(t, end);
  const T = (seconds) => t + seconds;
  phone(
    t,
    end,
    [
      { name: "register", at: T(0) },
      { name: "login", at: T(3.2) },
      { name: "install", at: T(4.6), same: true },
      { name: "login-filled", at: T(8.4), same: true },
      { name: "today-tall", at: T(10.6), pan: [T(12.2), T(17.4), 640] },
      { name: "courses", at: T(18.2) },
      { name: "course", at: T(20.8) },
      { name: "lecture", at: T(23.4) },
      { name: "tasks", at: T(26.2) },
      { name: "assignment", at: T(28.8) },
      { name: "graded", at: T(31.4) },
      { name: "exam-intro", at: T(34.2) },
      { name: "exam-q1", at: T(37) },
      { name: "exam-q1-answered", at: T(39.4), same: true },
      { name: "results-tall", at: T(42.2), pan: [T(43.8), T(47.2), 145] },
      { name: "announcements", at: T(48.2) },
      { name: "live", at: T(51) },
      { name: "today-light", at: T(53.8) },
      { name: "today", at: T(55.4), same: true },
      { name: "today-dark", at: T(57), same: true },
    ],
    [
      [T(2.9), 195, 607], // «متابعة»
      [T(7.9), 195, 725], // «تثبيت»
      [T(10.2), 195, 462], // «تسجيل الدخول»
      [T(17.9), 273, 814], // موادي
      [T(20.5), 195, 560], // a course
      [T(23.1), 240, 250], // a lecture
      [T(25.9), 195, 814], // المهام
      [T(28.5), 240, 215], // an assignment
      [T(36.7), 195, 744], // «ابدأ الاختبار»
      [T(39.2), 195, 297], // answer A
      [T(41.9), 39, 814], // أنا → النتائج
    ],
  );
  captions(t, end, "الطالب", [
    {
      at: T(0.4),
      until: T(4.6),
      title: "حساب برقم النظام في دقيقة",
      text: "يكتب رقمه واسمه كما في سجل الكلية، فيصله رمز التأكيد ويبدأ.",
    },
    {
      at: T(4.8),
      until: T(10.6),
      title: "يثبّتها كتطبيق، بلا متجر",
      text: "نافذة واحدة عند الدخول: «تثبيت»، فتصير أيقونة على شاشة هاتفه.",
    },
    {
      at: T(10.8),
      until: T(18.2),
      title: "يومه الدراسي أمامه",
      text: "الاختبار المفتوح، ما يستحق اليوم وغدًا، ومواعيد الأسبوع.",
    },
    {
      at: T(18.4),
      until: T(26.2),
      title: "مواده ومحاضراتها، متى شاء",
      text: "كل مادة بمحاضراتها ومراجعها وإعلاناتها ودرجاته فيها.",
    },
    {
      at: T(26.4),
      until: T(34.2),
      title: "يسلّم واجبه ويرى درجته",
      text: "عدّاد للوقت المتبقي، رفع الملف من الهاتف، ثم الدرجة وملاحظة الأستاذ.",
    },
    {
      at: T(34.4),
      until: T(42.2),
      title: "اختبارات إلكترونية بمؤقّت",
      text: "الإجابات تُحفظ فورًا. وإن انقطع الاتصال يكمل من حيث توقّف.",
    },
    {
      at: T(42.4),
      until: T(48.2),
      title: "نتائجه ومعدّله وكشف درجاته",
      text: "المعدل الفصلي والتراكمي، وتقدّمه في الخطة، وكشف يُطبع PDF.",
    },
    {
      at: T(48.4),
      until: T(53.8),
      title: "إعلانات الكلية والبث المباشر",
      text: "إعلانات الكلية وقسمه ومواده، ورابط المحاضرة المباشرة في موعدها.",
    },
    {
      at: T(54),
      until: end,
      title: "فاتح أو دافئ أو داكن",
      text: "مريحة للعين في كل وقت، وتعمل مع الاتصال الضعيف.",
    },
  ]);
  return end;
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
    [at + 1.0, 0],
    [at + 1.7, 1, "back"],
  ]);
  [".b1", ".b2", ".b3"].forEach((bar, i) =>
    timeline.add(part(bar), "g", [
      [at + 1.6 + i * 0.16, 0],
      [at + 2.05 + i * 0.16, 1, "back"],
    ]),
  );
  timeline.add(part(".hook"), "d", [
    [at + 2.2, 80],
    [at + 3.0, 0, "inOut"],
  ]);
  timeline.add(part(".dot"), "s", [
    [at + 2.9, 0],
    [at + 3.3, 1, "back"],
  ]);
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

const CHAPTERS = { student, credit };
const wanted =
  new URLSearchParams(location.search).get("chapters")?.split(",") ?? Object.keys(CHAPTERS);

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
if (!new URLSearchParams(location.search).has("render")) {
  const fit = () => {
    stage.style.transform = `scale(${Math.min(innerWidth / 1920, (innerHeight - 44) / 1080)})`;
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
