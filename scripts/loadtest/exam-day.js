// k6: the morning of an exam as the portal's own requests, against a server set as production is
// (LOADTEST_LIKE_PRODUCTION=1; README.md). Every student opens the sign-in page, signs in, sees
// «اليوم», opens the exam, answers, and hands in.
//   k6 run -e EXAM=<public_id> -e PASSWORD=… -e NETWORK=college scripts/loadtest/exam-day.js
// NETWORK=home    each student on an address of their own (phones on mobile data)
// NETWORK=college all of them behind one address (a lab, the college's Wi-Fi)
// ARRIVE=60       seconds over which they come; READ_MIN/READ_MAX seconds on a question
import { check, sleep } from "k6";
import http from "k6/http";
import { Counter, Trend } from "k6/metrics";

const BASE = __ENV.BASE || "http://127.0.0.1:8100";
const EXAM = __ENV.EXAM;
const PASSWORD = __ENV.PASSWORD;
const STUDENTS = Number(__ENV.STUDENTS || 500);
const ARRIVE = Number(__ENV.ARRIVE || 60);
const READ_MIN = Number(__ENV.READ_MIN || 2);
const READ_MAX = Number(__ENV.READ_MAX || 6);
const ONE_ADDRESS = __ENV.NETWORK === "college";

const saveAnswer = new Trend("save_answer_ms", true);
const signIn = new Trend("sign_in_ms", true); // one press of the button
const intoExam = new Trend("into_exam_ms", true); // from the sign-in page to the questions
const limited = new Counter("limited_429");
const broken = new Counter("broken_5xx");
const never = new Counter("never_entered");

export const options = {
  scenarios: {
    exam: {
      executor: "per-vu-iterations",
      vus: STUDENTS,
      iterations: 1,
      maxDuration: __ENV.MAX || "15m",
    },
  },
  summaryTrendStats: ["med", "p(95)", "p(99)", "max"],
  thresholds: {
    broken_5xx: ["count<1"],
    never_entered: ["count<1"],
    save_answer_ms: ["p(95)<800"],
    into_exam_ms: ["p(95)<60000"],
    "limited_429{name:me_signed_out}": ["count>=0"], // listed apart in the summary
    "limited_429{name:site}": ["count>=0"],
    "limited_429{name:csrf}": ["count>=0"],
    "limited_429{name:refresh}": ["count>=0"],
    "limited_429{name:login}": ["count>=0"],
    "limited_429{name:page}": ["count>=0"],
    "limited_429{name:start}": ["count>=0"],
    "http_req_duration{name:page}": ["p(95)<5000"],
    "http_req_duration{name:start}": ["p(95)<1500"],
    "http_req_duration{name:submit}": ["p(95)<1500"],
  },
};

const LIST = "page_size=100";
const SHELL = ["/api/v1/me", "/api/public/site", "/api/v1/notifications/unread-count"];
const TODAY = [
  ...SHELL,
  `/api/v1/assignments?${LIST}`,
  `/api/v1/lectures?${LIST}`,
  `/api/v1/live-sessions?${LIST}`,
  `/api/v1/exams?${LIST}`,
  `/api/v1/announcements?${LIST}`,
  "/api/v1/me/results",
  "/api/v1/me/courses",
  `/api/v1/regulations?${LIST}`,
];

export default function () {
  const n = String(__VU).padStart(4, "0");
  const address = ONE_ADDRESS ? "203.0.113.7" : `10.0.${__VU >> 8}.${__VU & 255}`;
  const jar = http.cookieJar();
  const params = (name) => ({
    headers: {
      "Content-Type": "application/json",
      "X-Forwarded-For": address,
      "X-CSRFToken": jar.cookiesForURL(BASE).csrftoken?.[0] || "",
    },
    tags: { name },
    timeout: "60s",
  });
  const count = (res, name) => {
    if (res.status === 429) limited.add(1, { name });
    if (res.status === 0 || res.status >= 500) broken.add(1, { name });
    return res;
  };
  const get = (path, name) => count(http.get(BASE + path, params(name)), name);
  const post = (path, body, name) =>
    count(http.post(BASE + path, body && JSON.stringify(body), params(name)), name);
  const page = (paths) =>
    http
      .batch(paths.map((p) => ["GET", BASE + p, null, params("page")]))
      .forEach((r) => count(r, "page"));

  sleep(Math.random() * ARRIVE);
  const came = Date.now();
  get("/api/public/site", "site");
  get("/api/v1/me", "me_signed_out"); // 401: not signed in yet
  post("/api/v1/auth/refresh", null, "refresh"); // the portal tries the old session first
  get("/api/public/csrf", "csrf"); // once, when the sign-in page opens
  let inside = false;
  for (let press = 0; press < 40 && !inside; press++) {
    if (press) sleep(8 + Math.random() * 4); // «حاول بعد قليل», and the student does
    const res = post(
      "/api/v1/auth/login",
      { identifier: `lt${n}@loadtest.ecst.test`, password: PASSWORD },
      "login",
    );
    if (res.status !== 429) signIn.add(res.timings.duration);
    inside = res.status === 200;
  }
  if (!inside) return never.add(1);
  page(TODAY);
  sleep(1 + Math.random() * 3);
  page([...SHELL, `/api/v1/exams/${EXAM}`]);
  sleep(1 + Math.random() * 3); // the rules
  const start = post(`/api/v1/exams/${EXAM}/start`, null, "start");
  if (!check(start, { started: (r) => r.status === 201 })) {
    console.warn(`start: ${start.status} ${String(start.body).slice(0, 200)}`);
    return never.add(1);
  }
  intoExam.add(Date.now() - came);

  const attempt = start.json();
  const mine = `/api/v1/exam-attempts/${attempt.public_id}`;
  let clock = Date.now();
  for (const question of attempt.questions) {
    sleep(READ_MIN + Math.random() * (READ_MAX - READ_MIN));
    if (Date.now() - clock > 30_000) {
      clock = Date.now();
      get(`${mine}/clock`, "clock");
    }
    const choice = question.choices[Math.floor(Math.random() * question.choices.length)].id;
    let saved = false;
    for (let go = 0; go < 6 && !saved; go++) {
      if (go) sleep(10); // the page sends its queue again every ten seconds
      const res = count(
        http.put(
          `${BASE}${mine}/answers/${question.id}`,
          JSON.stringify({ answer: choice }),
          params("answer"),
        ),
        "answer",
      );
      saveAnswer.add(res.timings.duration);
      saved = res.status === 204;
    }
    check(saved, { saved: (v) => v });
  }
  check(post(`${mine}/submit`, null, "submit"), { submitted: (r) => r.status === 200 });
  page([...SHELL, `${mine}/result`]);
}
