import { useQuery } from "@tanstack/react-query";
import { CalendarDays, ListChecks, Sparkles } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router";

import { Go } from "../../components/Go";
import { LiveBanner } from "../../components/LiveBanner";
import { isLive, joinLabel, meetingNow, useLiveSessions } from "../../lib/live";
import { PortalShell } from "../../components/PortalShell";
import { TrackWish } from "../../components/TrackWish";
import { AckBanner, NextStepCard, Panel } from "../../components/dashboard";
import { Card, CourseCode, ListStatus, SectionLabel } from "../../components/ui";
import { api, ok, everyPage } from "../../lib/api";
import { studiesAndWorks, useMe } from "../../lib/auth";
import { when, count, N, score } from "../../lib/format";
import { num } from "../../lib/reports";
import { dueLabel, taskState, useLectures, useMyCourses, useMyWork } from "../../lib/learning";
import { examPhase } from "../exams/Exams";
import { ALL } from "../../components/Pager";
import { ZONE, dayOf, dayStart, toWall } from "../../lib/time";

const DAY = 86_400_000;

function greeting(now = new Date()) {
  const h = Number(toWall(now).slice(11, 13));
  return h < 12 ? "صباح الخير" : "مساء الخير";
}

/** Boards: StudentToday (phone), DesktopStudentToday — a banner for what needs a signature,
 *  then two balanced columns: what is due (today, tomorrow, this week) beside what is new. */
export function Today() {
  const me = useMe();
  // What is theirs to hand in, of this term.
  const assignments = useMyWork();
  const lectures = useLectures("all");
  const courses = useMyCourses();
  const works = studiesAndWorks(me.data);
  const studied = new Set(
    (courses.data ?? []).filter((c) => c.my_role === "student").map((c) => c.offering_id),
  );
  const live = useLiveSessions();
  const exams = useQuery({
    queryKey: ["exams"],
    queryFn: async () =>
      everyPage((page) => api.GET("/api/v1/exams", { params: { query: { ...ALL, page } } })),
  });
  // Board StudentToday: «نتائج منشورة» and the department's and teachers' announcements sit with
  // what is new. Both lists are the student's own (no new endpoint).
  const results = useQuery({
    queryKey: ["me", "results"],
    queryFn: async () => ok(await api.GET("/api/v1/me/results")) ?? null,
  });
  const announcements = useQuery({
    queryKey: ["announcements"],
    queryFn: async () =>
      everyPage((page) =>
        api.GET("/api/v1/announcements", { params: { query: { ...ALL, page } } }),
      ),
  });
  const regulations = useQuery({
    queryKey: ["regulations"],
    queryFn: async () =>
      everyPage((page) => api.GET("/api/v1/regulations", { params: { query: { ...ALL, page } } })),
  });
  const dueSources = [assignments, live, exams];
  const dueLoading = dueSources.some((q) => q.isLoading);
  const dueFailed = dueSources.some((q) => q.isError);
  const freshSources = [lectures, assignments];
  const freshLoading = freshSources.some((q) => q.isLoading);
  const freshFailed = freshSources.some((q) => q.isError);
  const retry = (sources: { isError: boolean; refetch: () => unknown }[]) => () =>
    sources.filter((q) => q.isError).forEach((q) => void q.refetch());
  const now = Date.now();
  const first = me.data?.full_name_ar?.split(" ")[0] ?? "";
  const sessions = (live.data ?? []).filter((s) => s.status !== "cancelled");
  const liveNow = sessions.find((s) => isLive(s, now));
  const horizon = now + 2 * DAY;
  const agenda = [
    ...sessions
      .filter(
        (s) => new Date(s.ends_at).getTime() > now && new Date(s.starts_at).getTime() < horizon,
      )
      .map((s) => ({
        at: s.starts_at,
        key: `l-${s.public_id}`,
        code: s.course_code,
        title: `بث: ${s.course_name || s.title}`,
        meta: `${s.title} · ${s.host_name}`,
        to: "/live",
        href: meetingNow(s, now),
        action: meetingNow(s, now) ? joinLabel(s) : "صفحة البث",
        tag: new Date(s.starts_at).getTime() <= now ? "جارٍ" : "",
      })),
    ...(assignments.data ?? [])
      .filter(
        (a) =>
          ["today", "late"].includes(taskState(a, now)) ||
          (!a.mine && new Date(a.due_at).getTime() < horizon && new Date(a.due_at).getTime() > now),
      )
      .map((a) => ({
        at: a.due_at,
        key: `a-${a.public_id}`,
        code: a.course_code,
        title: `تسليم: ${a.title}`,
        meta: `${a.course_name} · ${count(Number(a.max_grade), N.mark)}`,
        to: `/assignments/${a.public_id}`,
        href: undefined,
        action: "فتح الواجب",
        tag: dueLabel(a.due_at, now),
      })),
    ...(exams.data ?? [])
      .filter(
        (e) =>
          !!e.my_attempts &&
          e.status === "published" &&
          examPhase(e, now).key !== "closed" &&
          new Date(e.opens_at).getTime() < horizon,
      )
      .map((e) => ({
        at: e.opens_at,
        key: `e-${e.public_id}`,
        code: e.course_code,
        title: e.title,
        meta: `${e.course_name} · ${count(e.duration_minutes, N.minute)} · ${count(e.questions_count, N.question)}`,
        to: `/exams/${e.public_id}`,
        href: undefined,
        action: "فتح الاختبار",
        tag: new Date(e.opens_at).getTime() <= now ? "مفتوح" : dueLabel(e.opens_at, now),
      })),
  ].sort((a, b) => a.at.localeCompare(b.at));
  // «يمكنك إنجازه الآن»: the first item on the agenda (mockups 2026-10-29).
  const next = agenda[0];
  // Later this week (after tomorrow, within 7 days): what to plan for (board DesktopStudentToday).
  const weekEnd = now + 7 * DAY;
  const later = [
    ...(assignments.data ?? [])
      .filter((a) => {
        const due = new Date(a.due_at).getTime();
        return !a.mine && due >= horizon && due < weekEnd;
      })
      .map((a) => ({
        at: a.due_at,
        key: `a-${a.public_id}`,
        code: a.course_code,
        title: a.title,
        meta: `${a.course_name} · تسليم`,
        to: `/assignments/${a.public_id}`,
      })),
    ...(exams.data ?? [])
      .filter((e) => {
        const opens = new Date(e.opens_at).getTime();
        return !!e.my_attempts && e.status === "published" && opens >= horizon && opens < weekEnd;
      })
      .map((e) => ({
        at: e.opens_at,
        key: `e-${e.public_id}`,
        code: e.course_code,
        title: e.title,
        meta: `${e.course_name} · ${count(e.duration_minutes, N.minute)}`,
        to: `/exams/${e.public_id}`,
      })),
  ].sort((a, b) => a.at.localeCompare(b.at));
  // The week's workload: assignments due in the seven days around today, done or not.
  const week = (assignments.data ?? []).filter((a) => {
    const due = new Date(a.due_at).getTime();
    return due > now - 7 * DAY && due < weekEnd;
  });
  const done = week.filter((a) => a.mine).length;
  const late = week.filter((a) => taskState(a, now) === "late").length;
  const pendingAck = (regulations.data ?? []).filter(
    (r) => r.requires_acknowledgement && r.acknowledged === false,
  );
  const fresh = (lectures.data ?? [])
    .filter(
      (l) =>
        (!works || studied.has(l.offering)) &&
        l.is_published &&
        l.published_at &&
        now - new Date(l.published_at).getTime() < 7 * DAY,
    )
    .sort((a, b) => (b.published_at ?? "").localeCompare(a.published_at ?? ""))
    .slice(0, 4);
  const graded = (assignments.data ?? []).filter((a) => a.mine?.graded).slice(0, 3);
  // Announcements about the student's courses, programme or department from the last week (the
  // college-wide ones have their own page and notifications).
  const news = (announcements.data ?? [])
    .filter((a) => {
      const age = now - new Date(a.publish_at ?? a.created_at).getTime();
      return a.scope !== "college" && age >= 0 && age < 7 * DAY;
    })
    .sort((a, b) => (b.publish_at ?? b.created_at).localeCompare(a.publish_at ?? a.created_at))
    .slice(0, 2);
  // Results published in the last month: the latest term, with its GPA.
  const published = (results.data?.terms ?? [])
    .filter((t) => t.published_at && now - new Date(t.published_at).getTime() < 30 * DAY)
    .sort((a, b) => (b.published_at ?? "").localeCompare(a.published_at ?? ""))[0];
  // The title's second line says what the day holds (board DesktopStudentToday: «4 مهام مستحقة ·
  // بث بعد 20 دقيقة»), not only the date.
  const midnight = dayStart(now, 1);
  // Late work is counted apart: a task overdue by weeks is not «due today».
  const tasks = agenda.filter((item) => !item.key.startsWith("l-"));
  const overdue = tasks.filter((item) => new Date(item.at).getTime() < now).length;
  const dueToday = tasks.filter((item) => {
    const at = new Date(item.at).getTime();
    return at >= now && at < midnight;
  }).length;
  const nextLive = sessions
    .filter((s) => {
      const starts = new Date(s.starts_at).getTime();
      return starts > now && starts - now < 3 * 3_600_000;
    })
    .sort((a, b) => a.starts_at.localeCompare(b.starts_at))[0];
  const dateLine = new Date().toLocaleDateString("ar-u-nu-latn", {
    timeZone: ZONE,
    weekday: "long",
    day: "numeric",
    month: "long",
  });
  return (
    <PortalShell
      title={`${greeting()}، ${first}`}
      subtitle={[
        dateLine,
        dueToday > 0 && `مستحق اليوم: ${count(dueToday, N.task)}`,
        overdue > 0 && `متأخر: ${count(overdue, N.task)}`,
        nextLive &&
          `بث بعد ${count(Math.max(1, Math.round((new Date(nextLive.starts_at).getTime() - now) / 60_000)), N.minute)}`,
      ]
        .filter(Boolean)
        .join(" · ")}
    >
      {liveNow && (
        <div className="mb-4">
          <LiveBanner
            session={liveNow}
            now={now}
            title={`${liveNow.course_name} — ${liveNow.title}`}
            meta={`${liveNow.host_name} · بدأ ${when(liveNow.starts_at)}`}
          />
        </div>
      )}
      {me.data?.student && <TrackWish student={me.data.student} />}
      {pendingAck.map((r) => (
        <div key={r.public_id} className="mb-4">
          <AckBanner
            to={`/regulations/${r.public_id}`}
            title={`${r.title} تنتظر إقرارك`}
            line="إقرار مطلوب قبل ما يشترطه من أعمال"
            label="اقرأ وأقرّ"
          />
        </div>
      ))}
      {next && (
        <div className="mb-6">
          <NextStepCard
            title={next.title}
            // A weekday alone is right only within the week; further off it needs the date.
            meta={`${next.meta} · ${new Date(next.at).toLocaleString("ar-u-nu-latn", {
              timeZone: ZONE,
              weekday: "long",
              ...(Math.abs(new Date(next.at).getTime() - now) > 6 * DAY
                ? { day: "numeric", month: "long" }
                : {}),
              hour: "numeric",
              minute: "2-digit",
            })}`}
            tag={next.tag || undefined}
            action={{ label: next.action, to: next.to, href: next.href }}
          />
        </div>
      )}
      <div className="lg:grid lg:grid-cols-2 lg:items-start lg:gap-6">
        <div className="space-y-6">
          <Panel
            title="مستحق اليوم والغد"
            icon={ListChecks}
            more={{ label: "كل المهام", to: "/tasks" }}
          >
            {agenda.map((item) => (
              <Go
                key={item.key}
                to={item.to}
                href={item.href}
                className="flex items-center gap-3 px-4 py-3 hover:bg-surface-alt"
              >
                {/* Today's items show their time; anything else its date (an item weeks late
                    showed «12:24 ص» as if it were today's). */}
                <span className="w-14 shrink-0 text-center text-xs text-text-muted">
                  {dayOf(item.at) === dayOf(now)
                    ? new Date(item.at).toLocaleTimeString("ar-u-nu-latn", {
                        timeZone: ZONE,
                        hour: "numeric",
                        minute: "2-digit",
                      })
                    : new Date(item.at).toLocaleDateString("ar-u-nu-latn", {
                        timeZone: ZONE,
                        day: "numeric",
                        month: "short",
                      })}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="line-clamp-2 font-semibold text-text">{item.title}</span>
                  <span className="block truncate text-xs text-text-muted">
                    <Coded code={item.code}>{item.meta}</Coded>
                  </span>
                </span>
                {item.tag && (
                  <span className="shrink-0 text-xs font-semibold text-warning-strong">
                    {item.tag}
                  </span>
                )}
              </Go>
            ))}
            <ListStatus
              hasItems={agenda.length > 0}
              loading={dueLoading}
              failed={dueFailed}
              onRetry={retry(dueSources)}
              empty="لا شيء مجدول اليوم وغدًا."
            />
          </Panel>
          {later.length > 0 && (
            <Panel title="المواعيد القادمة هذا الأسبوع" icon={CalendarDays}>
              {later.map((item) => {
                return (
                  <Link
                    key={item.key}
                    to={item.to}
                    className="flex items-center gap-3 px-4 py-3 hover:bg-surface-alt"
                  >
                    <span className="w-14 shrink-0 text-center text-xs leading-tight text-text-muted">
                      <b className="block text-sm text-text">
                        {new Date(item.at).toLocaleDateString("ar-u-nu-latn", {
                          timeZone: ZONE,
                          day: "numeric",
                          month: "short",
                        })}
                      </b>
                      {new Date(item.at).toLocaleDateString("ar-u-nu-latn", {
                        timeZone: ZONE,
                        weekday: "long",
                      })}
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="line-clamp-2 font-semibold text-text">{item.title}</span>
                      <span className="block truncate text-xs text-text-muted">
                        <Coded code={item.code}>{item.meta}</Coded>
                      </span>
                    </span>
                  </Link>
                );
              })}
            </Panel>
          )}
        </div>
        <aside className="mt-6 space-y-6 lg:mt-0">
          <Panel title="جديد في موادك" icon={Sparkles}>
            {published && (
              <Link
                to="/results"
                className="flex items-center gap-3 px-4 py-3 hover:bg-surface-alt"
              >
                <span className="min-w-0 flex-1">
                  <b className="block truncate text-sm text-text">
                    نُشرت نتائج {published.term_name}
                  </b>
                  <span className="text-xs text-text-muted">
                    نُشرت {when(published.published_at!)} · الكشف PDF من صفحة النتائج
                  </span>
                </span>
                {published.gpa && (
                  <span className="shrink-0 text-end text-xs text-text-muted">
                    المعدل
                    <b className="block text-sm text-text">{published.gpa}</b>
                  </span>
                )}
              </Link>
            )}
            {fresh.map((l) => {
              const code =
                (assignments.data ?? []).find((a) => a.offering === l.offering)?.course_code ?? "";
              return (
                <Link
                  key={l.public_id}
                  to={`/lectures/${l.public_id}`}
                  className="flex items-center gap-3 px-4 py-3 hover:bg-surface-alt"
                >
                  <span className="min-w-0 flex-1">
                    <b className="block truncate text-sm text-text">{l.title_ar}</b>
                    <span className="text-xs text-text-muted">
                      {code && (
                        <>
                          <CourseCode code={code} /> ·{" "}
                        </>
                      )}
                      رُفعت {when(l.published_at!)}
                    </span>
                  </span>
                </Link>
              );
            })}
            {graded.map((a) => (
              <Link
                key={a.public_id}
                to={`/assignments/${a.public_id}`}
                className="flex items-center gap-3 px-4 py-3 hover:bg-surface-alt"
              >
                <span className="min-w-0 flex-1">
                  <b className="block truncate text-sm text-text">تم تصحيح {a.title}</b>
                  <span className="text-xs text-text-muted">{a.course_name}</span>
                </span>
                <b className="text-sm text-success-strong">
                  {score(a.mine!.score, a.max_grade ?? 0)}
                </b>
              </Link>
            ))}
            {news.map((a) => (
              <Link
                key={a.public_id}
                to="/announcements"
                className="flex items-center gap-3 px-4 py-3 hover:bg-surface-alt"
              >
                <span className="min-w-0 flex-1">
                  <b className="block truncate text-sm text-text">{a.title}</b>
                  <span className="text-xs text-text-muted">
                    إعلان من {a.author} · {when(a.publish_at ?? a.created_at)}
                  </span>
                </span>
              </Link>
            ))}
            <ListStatus
              hasItems={fresh.length > 0 || graded.length > 0 || news.length > 0 || !!published}
              loading={freshLoading}
              failed={freshFailed}
              onRetry={retry(freshSources)}
              empty="لا جديد هذا الأسبوع."
            />
          </Panel>
          {week.length > 0 && (
            <section>
              <SectionLabel>حجم العمل هذا الأسبوع</SectionLabel>
              <Card className="px-4 py-3">
                <p className="text-xs text-text-muted">
                  {count(week.length, N.task)} · أُنجز {num(done)}
                  {late > 0 && <span className="text-danger-strong"> · متأخر {num(late)}</span>}
                </p>
                {/* One segment per task, filled when handed in. */}
                <div className="mt-2 flex gap-1" aria-hidden="true">
                  {week.map((a) => (
                    <span
                      key={a.public_id}
                      className={`h-2 flex-1 rounded-full ${a.mine ? "bg-primary" : taskState(a, now) === "late" ? "bg-danger" : "bg-surface-alt"}`}
                    />
                  ))}
                </div>
              </Card>
            </section>
          )}
        </aside>
      </div>
    </PortalShell>
  );
}

/** A row's second line, led by the course code when there is one (boards: «IT 201 · …»). */
function Coded({ code, children }: { code?: string; children: ReactNode }) {
  return (
    <>
      {code && (
        <>
          <CourseCode code={code} /> ·{" "}
        </>
      )}
      {children}
    </>
  );
}
