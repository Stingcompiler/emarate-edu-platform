import { useQuery } from "@tanstack/react-query";
import { CheckCircle2 } from "lucide-react";
import { Link } from "react-router";

import { PortalShell } from "../../components/PortalShell";
import { ProgressRing } from "../../components/motion";
import { Card, CourseCode, EmptyState, SectionLabel } from "../../components/ui";
import { api, everyPage } from "../../lib/api";
import { type TaskState, dueLabel, taskState, useMyWork } from "../../lib/learning";
import { examPhase } from "../exams/Exams";
import { type Noun, count, N } from "../../lib/format";
import { ALL } from "../../components/Pager";
import { WhenEmpty } from "../../components/WhenEmpty";
import { dayOf, dayStart } from "../../lib/time";

const GROUPS: { key: TaskState[]; label: string }[] = [
  { key: ["late"], label: "متأخر" },
  { key: ["today"], label: "اليوم" },
  { key: ["week"], label: "خلال 7 أيام" },
  { key: ["later"], label: "لاحقًا" },
  { key: ["submitted", "graded"], label: "مكتمل" },
];

const UPCOMING: Noun = {
  one: "مهمة قادمة",
  two: "مهمتان قادمتان",
  few: "مهام قادمة",
  many: "مهمة قادمة",
};

/** Board: StudentTasks (phone); desktop derived — groups in two columns. */
export function Tasks() {
  const assignments = useMyWork();
  const exams = useQuery({
    queryKey: ["exams"],
    queryFn: async () =>
      everyPage((page) => api.GET("/api/v1/exams", { params: { query: { ...ALL, page } } })),
  });
  const now = Date.now();
  const list = (assignments.data ?? [])
    .filter((a) => a.status !== "draft")
    .sort((a, b) => a.due_at.localeCompare(b.due_at));
  const upcomingExams = (exams.data ?? []).filter(
    (e) => !!e.my_attempts && e.status === "published" && examPhase(e, now).key !== "closed",
  );
  // Each exam under its own day, as a task is: the open ones and today's first.
  const examGroup = (e: { opens_at: string }): TaskState => {
    const opens = Date.parse(e.opens_at);
    if (opens <= now || dayOf(opens) === dayOf(now)) return "today";
    return opens < dayStart(now, 8) ? "week" : "later";
  };
  const open = list.filter((a) => !["submitted", "graded"].includes(taskState(a)));
  return (
    <PortalShell
      title="المهام"
      subtitle={
        assignments.data
          ? `${count(open.length, UPCOMING)}${upcomingExams.length ? ` · ${count(upcomingExams.length, N.exam)}` : ""}`
          : undefined
      }
      titleAction={
        list.length > 0 ? (
          <ProgressRing
            value={list.length - open.length}
            max={list.length}
            label={`أنجزت ${(list.length - open.length).toLocaleString("ar-u-nu-latn")} من ${list.length.toLocaleString("ar-u-nu-latn")}`}
          >
            {`${(list.length - open.length).toLocaleString("ar-u-nu-latn")}/${list.length.toLocaleString("ar-u-nu-latn")}`}
          </ProgressRing>
        ) : undefined
      }
    >
      {!list.length && !upcomingExams.length ? (
        <Card>
          <WhenEmpty of={[assignments, exams]}>
            <EmptyState icon={<CheckCircle2 size={24} aria-hidden />} title="لا مهام الآن" />
          </WhenEmpty>
        </Card>
      ) : (
        <div className="lg:grid lg:grid-cols-2 lg:gap-6">
          {GROUPS.map((g) => {
            const items = list.filter((a) => g.key.includes(taskState(a, now)));
            const due = upcomingExams
              .filter((e) => g.key.includes(examGroup(e)))
              .sort((a, b) => a.opens_at.localeCompare(b.opens_at));
            if (!items.length && !due.length) return null;
            return (
              <section key={g.label}>
                <SectionLabel>
                  {g.label} · {(items.length + due.length).toLocaleString("ar-u-nu-latn")}
                </SectionLabel>
                <Card className="motion-stagger divide-y divide-border-soft">
                  {items.map((a) => {
                    const state = taskState(a, now);
                    return (
                      <Link
                        key={a.public_id}
                        to={`/assignments/${a.public_id}`}
                        className="flex items-center gap-3 px-4 py-3 hover:bg-surface-alt"
                      >
                        <span className="min-w-0 flex-1">
                          <span className="block truncate font-semibold text-text">{a.title}</span>
                          <span className="text-xs text-text-muted">
                            <CourseCode code={a.course_code} /> · {a.course_name} ·{" "}
                            {count(Number(a.max_grade), N.mark)}
                            {state === "late" && a.late_policy === "penalty"
                              ? ` · خصم ${a.late_penalty_percent}٪`
                              : ""}
                          </span>
                        </span>
                        <span
                          className={`shrink-0 text-xs font-semibold ${state === "late" ? "text-danger-strong" : state === "graded" ? "text-success-strong" : "text-text-muted"}`}
                        >
                          {state === "graded"
                            ? `${Number(a.mine!.score).toLocaleString("ar-u-nu-latn")}/${Number(a.max_grade).toLocaleString("ar-u-nu-latn")}`
                            : state === "submitted"
                              ? "سُلِّم"
                              : dueLabel(a.due_at, now)}
                        </span>
                      </Link>
                    );
                  })}
                  {due.map((e) => (
                    <Link
                      key={e.public_id}
                      to={`/exams/${e.public_id}`}
                      className="flex items-center gap-3 px-4 py-3 hover:bg-surface-alt"
                    >
                      <span className="min-w-0 flex-1">
                        <span className="block truncate font-semibold text-text">{e.title}</span>
                        <span className="text-xs text-text-muted">
                          <CourseCode code={e.course_code} /> · اختبار ·{" "}
                          {count(e.duration_minutes, N.minute)} ·{" "}
                          {count(e.questions_count, N.question)}
                        </span>
                      </span>
                      <span className="shrink-0 text-xs font-semibold text-warning-strong">
                        {new Date(e.opens_at).getTime() <= now
                          ? "مفتوح الآن"
                          : dueLabel(e.opens_at, now)}
                      </span>
                    </Link>
                  ))}
                </Card>
              </section>
            );
          })}
        </div>
      )}
    </PortalShell>
  );
}
