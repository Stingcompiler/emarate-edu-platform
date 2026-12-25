import type { Schemas } from "@ecst/api";
import { useQuery } from "@tanstack/react-query";
import { Award } from "lucide-react";
import { useState } from "react";

import { Link } from "react-router";

import { PortalShell } from "../../components/PortalShell";
import {
  Button,
  Card,
  Chip,
  CodeTile,
  EmptyState,
  StatusBadge,
  STATUS_LABELS,
  splitCode,
} from "../../components/ui";
import { api, ok } from "../../lib/api";
import { useMe } from "../../lib/auth";
import { count, N, levelSemester, ltr, semester } from "../../lib/format";
import { latestPassedHours } from "../../lib/results";
import { ZONE } from "../../lib/time";

type Term = Schemas["MyTerm"];
type Plan = Schemas["MyPlanProgress"];
const date = new Intl.DateTimeFormat("ar-u-nu-latn", {
  timeZone: ZONE,
  day: "numeric",
  month: "long",
});

/**
 * Boards: StudentResults (phone) and DesktopStudentResults (desktop).
 * Not built yet: coursework/final split (the file carries totals) and the PDF
 * transcript (Phase 8 reports).
 */
/** "91", "67.5" — not "91.00". */
const mark = (v: string | number) =>
  Number(v).toLocaleString("ar-u-nu-latn", { maximumFractionDigits: 2 });

export function MyResults() {
  const me = useMe();
  const results = useQuery({
    queryKey: ["me", "results"],
    queryFn: async () => ok(await api.GET("/api/v1/me/results")) ?? null,
  });
  const [picked, setPicked] = useState<number | null>(null);
  const data = results.data;
  const terms = data?.terms ?? [];
  const term = terms.find((t) => t.term === picked) ?? terms[0];
  // Hours earned: from the study plan when the program has one, otherwise the published
  // courses passed across every shown term. Either way a retaken course counts once, by its
  // latest pass/fail attempt (L3-004): terms come newest first, so the first one seen wins.
  const plan = data?.plan ?? null;
  const earnedHours = plan?.earned_hours ?? latestPassedHours(terms);
  const student = me.data?.student;

  return (
    <PortalShell
      title="النتائج"
      subtitle={
        student
          ? `${ltr(student.university_number)} · ${student.program} · ${levelSemester(student.level, student.semester)}`
          : undefined
      }
      titleAction={
        term ? (
          <Link to="/print/my-results" className="text-sm font-semibold text-primary">
            طباعة / PDF
          </Link>
        ) : undefined
      }
    >
      {/* Loading, failure and «no results yet» are three different things (review UX3): a
          failed request said «no results published». */}
      {results.isPending ? (
        <Card className="p-6 text-center text-sm text-text-muted" aria-busy="true">
          جارٍ تحميل نتائجك…
        </Card>
      ) : results.isError ? (
        <Card>
          <EmptyState icon={<Award size={24} aria-hidden />} title="تعذّر تحميل نتائجك الآن">
            لم تفقد شيئًا؛ تحقّق من الاتصال ثم أعد المحاولة.
          </EmptyState>
          <div className="flex justify-center pb-6">
            <Button variant="secondary" onClick={() => void results.refetch()}>
              إعادة المحاولة
            </Button>
          </div>
        </Card>
      ) : !term ? (
        <Card>
          <EmptyState icon={<Award size={24} aria-hidden />} title="لا نتائج منشورة بعد">
            ستظهر نتائجك هنا فور نشرها، وسيصلك إشعار.
          </EmptyState>
        </Card>
      ) : (
        <div className="lg:grid lg:grid-cols-[minmax(0,1fr)_300px] lg:items-start lg:gap-6">
          <div className="min-w-0">
            <div
              className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 lg:mx-0 lg:px-0"
              role="tablist"
              aria-label="الفصول"
            >
              {terms.map((t) => (
                <Chip
                  key={t.term}
                  role="tab"
                  aria-selected={t.term === term.term}
                  active={t.term === term.term}
                  onClick={() => setPicked(t.term)}
                >
                  {t.term_name}
                </Chip>
              ))}
            </div>
            <TermSummary term={term} cumulative={data?.cumulative_gpa ?? null} />
            <TermRows term={term} show={data?.show ?? {}} />
            {data?.notice && (
              <p className="mt-4 px-1 text-xs leading-relaxed text-text-muted">{data.notice}</p>
            )}
            <p className="mt-2 px-1 text-xs text-text-muted">
              أي تعديل لاحق على نتيجة معتمدة يصلك بإشعار.
            </p>
            {plan && (
              <div className="mt-5 lg:hidden">
                <PlanProgress plan={plan} />
              </div>
            )}
          </div>
          <aside className="hidden space-y-4 lg:block">
            {data?.cumulative_gpa && (
              // Board DesktopStudentResults: the cumulative GPA as the page's headline figure.
              <div className="rounded-lg bg-header p-5 text-center text-white">
                <p className="text-xs text-navy-200">المعدل التراكمي</p>
                <p className="mt-1 text-5xl font-bold">{data.cumulative_gpa}</p>
                <p className="mt-2 text-xs text-navy-200">
                  {count(earnedHours, N.hour)} مكتسبة
                  {plan && ` من ${plan.total_hours.toLocaleString("ar-u-nu-latn")}`}
                </p>
                <ul className="mt-4 grid grid-cols-3 gap-2">
                  {terms.map((t) => (
                    <li key={t.term} className="rounded-lg bg-white/10 px-2 py-2">
                      <b className="block text-base">{t.gpa ?? "—"}</b>
                      <span className="text-[11px] text-navy-200">{t.term_name}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {plan && <PlanProgress plan={plan} />}
          </aside>
        </div>
      )}
    </PortalShell>
  );
}

/** Board DesktopStudentResults «التقدم في الخطة»: hours earned of each level's plan. */
function PlanProgress({ plan }: { plan: Plan }) {
  const n = (v: number) => v.toLocaleString("ar-u-nu-latn");
  return (
    <Card className="p-4">
      <h2 className="text-sm font-bold text-text">التقدم في الخطة</h2>
      <ul className="mt-3 space-y-3">
        {plan.levels.map((l) => (
          <li key={l.level}>
            <div className="flex items-baseline justify-between text-xs">
              <span className="font-semibold text-text">المستوى {n(l.level)}</span>
              <span className="text-text-muted" dir="ltr">
                {n(l.earned)}/{n(l.required)}
              </span>
            </div>
            <div
              className="mt-1 h-1.5 overflow-hidden rounded-full bg-surface-alt"
              role="progressbar"
              aria-label={`ساعات المستوى ${n(l.level)}`}
              aria-valuemin={0}
              aria-valuemax={l.required}
              aria-valuenow={Math.min(l.earned, l.required)}
            >
              <span
                className={`motion-grow block h-full rounded-full ${l.earned >= l.required ? "bg-success" : "bg-primary"}`}
                style={{ width: `${Math.min(100, (100 * l.earned) / l.required)}%` }}
              />
            </div>
            {(l.semesters?.length ?? 0) > 1 && (
              <p className="mt-1 flex flex-wrap gap-x-3 text-xs text-text-muted">
                {l.semesters.map((x) => (
                  <span key={x.semester}>
                    {semester(l.level, x.semester)}{" "}
                    <span dir="ltr">
                      {n(x.earned)}/{n(x.required)}
                    </span>
                  </span>
                ))}
              </p>
            )}
          </li>
        ))}
      </ul>
      <p className="mt-3 text-xs text-text-muted">
        {count(plan.earned_hours, N.hour)} مكتسبة من {n(plan.total_hours)}
      </p>
    </Card>
  );
}

function TermSummary({ term, cumulative }: { term: Term; cumulative: string | null }) {
  const passed = term.results.filter((r) => r.status === "pass").length;
  const stats = [
    { label: "المعدل الفصلي", value: term.gpa ?? "—" },
    { label: "التراكمي", value: cumulative ?? "—" },
    { label: "ساعة", value: term.credit_hours.toLocaleString("ar-u-nu-latn") },
    { label: "ناجح", value: `${passed}/${term.results.length}` },
  ];
  return (
    // The column minimum is in rem, so enlarged text wraps the figures into two rows instead of
    // pressing «15» against «3.40» (review 2026-10-04 UX4); the 1px gaps draw the dividers.
    <Card className="mt-4 grid grid-cols-[repeat(auto-fit,minmax(4.5rem,1fr))] gap-px overflow-hidden bg-border-soft">
      {stats.map((s) => (
        <div key={s.label} className="bg-surface px-2 py-3 text-center">
          <p className="text-lg font-bold break-words text-text tabular-nums">
            <bdi>{s.value}</bdi>
          </p>
          <p className="text-xs text-text-muted">{s.label}</p>
        </div>
      ))}
    </Card>
  );
}

function TermRows({ term, show }: { term: Term; show: Record<string, boolean> }) {
  return (
    <section className="mt-5">
      <div className="mb-2 flex items-baseline justify-between px-1">
        <h2 className="text-xs font-semibold text-text-muted">المواد</h2>
        {term.published_at && (
          <span className="text-xs text-text-muted">
            نُشرت {date.format(new Date(term.published_at))}
          </span>
        )}
      </div>
      {/* Phone: cards */}
      <Card className="divide-y divide-border-soft lg:hidden">
        {term.results.map((r) => {
          const [top, bottom] = splitCode(r.course_code);
          return (
            <div key={r.course_code} className="flex items-center gap-3 px-4 py-3">
              <CodeTile top={top} bottom={bottom} />
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-semibold text-text">{r.course_name}</p>
                <p className="text-xs text-text-muted">
                  {r.course_code} · {count(r.credit_hours, N.hour)}
                  {r.correction_pending && " · طلب تعديل قيد النظر"}
                </p>
              </div>
              <div className="text-end">
                {show.letter && (
                  <p className="text-lg font-bold text-text" dir="ltr">
                    {r.letter || "—"}
                  </p>
                )}
                {show.score && (
                  <p className="text-xs text-text-muted">
                    {r.score != null ? mark(r.score) : STATUS_LABELS[r.status]}
                  </p>
                )}
              </div>
            </div>
          );
        })}
      </Card>
      {/* Desktop: table */}
      <Card framed className="hidden overflow-hidden lg:block">
        <table className="w-full text-sm">
          <thead className="bg-surface-alt text-xs text-text-muted">
            <tr>
              <th className="px-4 py-2.5 text-start font-medium">المادة</th>
              <th className="px-3 py-2.5 font-medium">الساعات</th>
              {show.score && <th className="px-3 py-2.5 font-medium">المجموع</th>}
              {show.letter && <th className="px-3 py-2.5 font-medium">التقدير</th>}
              {show.points && <th className="px-3 py-2.5 font-medium">النقاط</th>}
              <th className="px-4 py-2.5 text-start font-medium">الحالة</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border-soft">
            {term.results.map((r) => (
              <tr key={r.course_code}>
                <td className="px-4 py-3">
                  <span className="font-semibold text-text">{r.course_name}</span>
                  <bdi dir="ltr" className="ms-2 text-xs text-text-muted">
                    {r.course_code}
                  </bdi>
                </td>
                <td className="px-3 text-center">{r.credit_hours}</td>
                {show.score && (
                  <td className="px-3 text-center">{r.score != null ? mark(r.score) : "—"}</td>
                )}
                {show.letter && (
                  <td className="px-3 text-center font-bold" dir="ltr">
                    {r.letter || "—"}
                  </td>
                )}
                {show.points && <td className="px-3 text-center">{r.grade_points ?? "—"}</td>}
                <td className="px-4">
                  {r.correction_pending ? (
                    <StatusBadge status="pending" label="طلب تعديل قيد النظر" />
                  ) : (
                    <StatusBadge status={r.status} label={STATUS_LABELS[r.status] ?? r.status} />
                  )}
                </td>
              </tr>
            ))}
          </tbody>
          <tfoot className="bg-surface-alt text-sm font-semibold">
            <tr>
              <td className="px-4 py-2.5">المعدل الفصلي</td>
              <td className="px-3 text-center">{term.credit_hours}</td>
              <td colSpan={4} className="px-4 text-start">
                {term.gpa ?? "—"}
              </td>
            </tr>
          </tfoot>
        </table>
      </Card>
    </section>
  );
}
