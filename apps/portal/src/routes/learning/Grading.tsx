import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, ChevronLeft } from "lucide-react";
import { Link } from "react-router";

import { PortalShell } from "../../components/PortalShell";
import { ProgressRing } from "../../components/motion";
import {
  Avatar,
  Card,
  Chip,
  EmptyState,
  FilterBar,
  SectionLabel,
  StatusBadge,
} from "../../components/ui";
import { api, ok } from "../../lib/api";
import { score, when } from "../../lib/format";
import { initials } from "../../lib/reports";
import { useKept } from "../../lib/kept";
import { WhenEmpty } from "../../components/WhenEmpty";

type Status = "pending" | "suggested" | "late" | "done";

export function useGradingQueue(status: Status = "pending", enabled = true) {
  return useQuery({
    queryKey: ["grading", status],
    enabled,
    queryFn: async () =>
      ok(await api.GET("/api/v1/grading-queue", { params: { query: { status } } })) ?? null,
  });
}

/** Board: TeacherGrading (phone); desktop derived — groups side by side. Oldest first, one request. */
export function Grading() {
  const [filter, setFilter] = useKept<Status>("show", "pending", [
    "pending",
    "suggested",
    "late",
    "done",
  ]);
  const queue = useGradingQueue(filter);
  const q = queue.data;
  const counts = q?.counts ?? { pending: 0, suggested: 0, late: 0, done: 0 };
  // «تصحيح متسلسل — ابدأ من الأقدم» (board TeacherGrading): the oldest waiting submission;
  // «اعتماد وحفظ ثم التالي» then walks the queue.
  const oldest =
    filter === "done"
      ? undefined
      : (q?.groups ?? [])
          .flatMap((g) => g.submissions)
          .sort((x, y) =>
            (x.current_version?.submitted_at ?? x.first_submitted_at ?? "").localeCompare(
              y.current_version?.submitted_at ?? y.first_submitted_at ?? "",
            ),
          )[0];
  return (
    <PortalShell
      title="التصحيح"
      subtitle={
        q
          ? `${counts.pending.toLocaleString("ar-u-nu-latn")} بانتظارك · ${counts.suggested.toLocaleString("ar-u-nu-latn")} باقتراح آلي جاهز للاعتماد`
          : undefined
      }
      titleAction={
        counts.done + counts.pending > 0 ? (
          <ProgressRing
            value={counts.done}
            max={counts.done + counts.pending}
            label={`صُحّح ${counts.done.toLocaleString("ar-u-nu-latn")} من ${(counts.done + counts.pending).toLocaleString("ar-u-nu-latn")}`}
          >
            {`${Math.round((counts.done / (counts.done + counts.pending)) * 100).toLocaleString("ar-u-nu-latn")}٪`}
          </ProgressRing>
        ) : undefined
      }
    >
      <FilterBar>
        <div className="flex flex-wrap gap-2">
          {(
            [
              ["pending", "بانتظار"],
              ["suggested", "باقتراح آلي"],
              ["late", "متأخر"],
              ["done", "مصحح"],
            ] as const
          ).map(([k, l]) => (
            <Chip key={k} active={filter === k} onClick={() => setFilter(k)}>
              {l} {q ? counts[k].toLocaleString("ar-u-nu-latn") : ""}
            </Chip>
          ))}
        </div>
      </FilterBar>
      {oldest && (
        <Link
          to={`/submissions/${oldest.public_id}`}
          className="mt-4 flex items-center gap-3 rounded-lg bg-header p-4 text-white shadow-sm hover:opacity-95"
        >
          <span className="min-w-0 flex-1">
            <b className="block">تصحيح متسلسل — ابدأ من الأقدم</b>
            <span className="text-xs text-navy-100">
              {oldest.student.full_name_ar} · احفظ وانتقل للتالي دون العودة إلى القائمة
            </span>
          </span>
          <ChevronLeft size={20} aria-hidden className="ltr:rotate-180" />
        </Link>
      )}
      <div className="mt-4 grid gap-6 lg:grid-cols-2">
        {(q?.groups ?? []).map(({ assignment: a, submissions }) => (
          <section key={a.public_id}>
            <SectionLabel>
              <bdi>{a.course_code}</bdi> · {a.title} ·{" "}
              {submissions.length.toLocaleString("ar-u-nu-latn")}
            </SectionLabel>
            <Card className="motion-stagger divide-y divide-border-soft">
              {submissions.map((r) => (
                <Link
                  key={r.public_id}
                  to={`/submissions/${r.public_id}`}
                  className="flex items-center gap-3 px-4 py-3 hover:bg-surface-alt"
                >
                  <Avatar text={initials(r.student.full_name_ar)} size="md" tone="primary" />
                  <span className="min-w-0 flex-1">
                    <b className="block truncate text-sm text-text">{r.student.full_name_ar}</b>
                    <span className="text-xs text-text-muted">
                      {when(r.current_version?.submitted_at ?? r.first_submitted_at)}
                      {r.versions_count > 1
                        ? ` · إعادة تسليم — الإصدار ${r.versions_count.toLocaleString("ar-u-nu-latn")}`
                        : ""}
                      {r.is_late ? " · متأخر" : ""}
                    </span>
                  </span>
                  <span className="shrink-0 text-xs font-semibold">
                    {r.grade?.status === "approved" ? (
                      <span className="text-success-strong">
                        {score(r.grade.final_score, a.max_grade ?? 0)}
                      </span>
                    ) : r.grade ? (
                      <span className="text-warning-strong">
                        {Number(r.grade.score).toLocaleString("ar-u-nu-latn")} مقترح
                      </span>
                    ) : (
                      <StatusBadge status="new" label="جديد" />
                    )}
                  </span>
                </Link>
              ))}
            </Card>
          </section>
        ))}
      </div>
      {!q?.groups.length && (
        <Card className="mt-4">
          <WhenEmpty of={queue}>
            <EmptyState icon={<CheckCircle2 size={24} aria-hidden />} title="لا شيء هنا" />
          </WhenEmpty>
        </Card>
      )}
    </PortalShell>
  );
}
