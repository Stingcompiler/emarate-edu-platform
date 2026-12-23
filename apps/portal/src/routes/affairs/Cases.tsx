import { useQuery } from "@tanstack/react-query";
import { FolderLock, Plus } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";

import { PortalShell } from "../../components/PortalShell";
import {
  FilterBar,
  Button,
  Card,
  Chip,
  EmptyState,
  SectionLabel,
  StatusBadge,
  STATUS_LABELS,
} from "../../components/ui";
import { api, everyPage } from "../../lib/api";
import { useMe } from "../../lib/auth";
import { when, count, N } from "../../lib/format";
import { can } from "../../lib/nav";
import { ALL, Pager, useLocalPages } from "../../components/Pager";
import { Select } from "../../components/Select";
import { useKept } from "../../lib/kept";
import { WhenEmpty } from "../../components/WhenEmpty";

export const KIND = {
  exam_misconduct: { short: "غش", label: "غش امتحان" },
  academic: { short: "أك", label: "أكاديمية" },
  conduct: { short: "سل", label: "سلوكية" },
  welfare: { short: "اج", label: "اجتماعية" },
} as const;
type Tab = "open" | "reports" | "closed";

export const EVENTS: Record<string, string> = {
  opened: "فُتحت",
  note: "ملاحظة",
  decided: "قرار",
  published: "نُشرت للطالب",
  closed: "أُغلقت",
  reopened: "أُعيد فتحها",
};

/** Boards: StudentAffairsCases (phone) and DesktopStudentAffairsCases (desktop table, the chosen
 *  case previewed beside it from xl). */
export function Cases() {
  const me = useMe();
  const manager = can(me.data, "cases.manage");
  // A misconduct report's notification opens «البلاغات» (?tab=reports).
  const [tab, setTab] = useKept<Tab>("tab", "open", ["open", "closed", "reports"]);
  const [kind, setKind] = useKept<string>("kind", "");
  const cases = useQuery({
    queryKey: ["cases"],
    queryFn: async () =>
      everyPage((page) => api.GET("/api/v1/cases", { params: { query: { ...ALL, page } } })),
  });
  const reports = useQuery({
    queryKey: ["misconduct-reports"],
    queryFn: async () =>
      everyPage((page) =>
        api.GET("/api/v1/misconduct-reports", {
          params: { query: { ...ALL, page, status: "new" } },
        }),
      ),
  });
  const all = cases.data ?? [];
  const open = all.filter((c) => c.status !== "closed");
  const shown = (tab === "closed" ? all.filter((c) => c.status === "closed") : open).filter(
    (c) => !kind || c.kind === kind,
  );
  const paged = useLocalPages(shown, [tab, kind]);
  // The case shown beside the table on wide screens (board DesktopStudentAffairsCases).
  const [previewId, setPreviewId] = useState<string | null>(null);
  const preview = paged.shown.find((c) => c.public_id === previewId) ?? paged.shown[0];
  const age = (iso: string) => Math.floor((Date.now() - new Date(iso).getTime()) / 86_400_000);

  return (
    <PortalShell
      title="الحالات"
      subtitle={`${cases.data ? `${open.length.toLocaleString("ar-u-nu-latn")} مفتوحة · ` : ""}سرية — لا يراها إلا المخوَّلون والطالب المعني بعد النشر`}
      titleAction={
        manager ? (
          <Link to="/cases/new">
            <Button size="sm">
              <Plus size={16} aria-hidden />
              حالة
            </Button>
          </Link>
        ) : undefined
      }
    >
      <FilterBar>
        <div className="flex flex-wrap gap-2">
          <Chip active={tab === "open"} onClick={() => setTab("open")}>
            مفتوحة {open.length}
          </Chip>
          <Chip active={tab === "reports"} onClick={() => setTab("reports")}>
            بلاغات جديدة {reports.data?.length ?? 0}
          </Chip>
          <Chip active={tab === "closed"} onClick={() => setTab("closed")}>
            مقفلة {all.length - open.length}
          </Chip>
          {tab !== "reports" && (
            <Select
              aria-label="النوع"
              value={kind}
              onChange={(e) => setKind(e.target.value)}
              className="min-h-9 rounded-full border border-border-soft bg-surface px-3 text-sm"
            >
              <option value="">كل الأنواع</option>
              {Object.entries(KIND).map(([key, k]) => (
                <option key={key} value={key}>
                  {k.label}
                </option>
              ))}
            </Select>
          )}
        </div>
      </FilterBar>

      {tab === "reports" ? (
        <>
          <SectionLabel>بلاغات جديدة من الأساتذة</SectionLabel>
          {!reports.data?.length ? (
            <Card>
              <WhenEmpty of={reports}>
                <EmptyState icon={<FolderLock size={24} aria-hidden />} title="لا بلاغات جديدة" />
              </WhenEmpty>
            </Card>
          ) : (
            <Card className="divide-y divide-border-soft">
              {reports.data.map((r) => {
                const row = (
                  <>
                    <KindTile kind="exam_misconduct" />
                    <span className="min-w-0 flex-1">
                      <span className="block text-sm font-semibold text-text">
                        {r.student.full_name_ar} ·{" "}
                        <span dir="ltr">{r.student.university_number}</span>
                      </span>
                      <span className="text-xs text-text-muted">
                        {r.course_code} · {r.reported_by} · {when(r.created_at)}
                      </span>
                    </span>
                    <StatusBadge status="new" label="جديد" />
                  </>
                );
                const look = "flex items-center gap-3 px-4 py-3";
                // Student affairs turns a report into a case; the others only read it here.
                return manager ? (
                  <Link
                    key={r.public_id}
                    to={`/cases/new?report=${r.public_id}`}
                    className={`${look} hover:bg-surface-alt`}
                  >
                    {row}
                  </Link>
                ) : (
                  <div key={r.public_id} className={look}>
                    {row}
                  </div>
                );
              })}
            </Card>
          )}
        </>
      ) : !shown.length ? (
        <Card className="mt-4">
          <WhenEmpty of={cases}>
            <EmptyState icon={<FolderLock size={24} aria-hidden />} title="لا حالات هنا" />
          </WhenEmpty>
        </Card>
      ) : (
        <>
          {/* Phone: cards */}
          <Card className="mt-4 divide-y divide-border-soft lg:hidden">
            {paged.shown.map((c) => (
              <Link
                key={c.public_id}
                to={`/cases/${c.public_id}`}
                className="flex items-center gap-3 px-4 py-3 hover:bg-surface-alt"
              >
                <KindTile kind={c.kind} />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-semibold text-text">
                    {c.student.full_name_ar} · <span dir="ltr">{c.student.university_number}</span>
                  </span>
                  <span className="block truncate text-xs text-text-muted">{c.title}</span>
                </span>
                <span
                  className={`text-xs ${age(c.created_at) > 14 ? "font-semibold text-danger-strong" : "text-text-muted"}`}
                >
                  {ageLabel(age(c.created_at))}
                </span>
              </Link>
            ))}
          </Card>
          {/* Desktop: table, and from xl the chosen case beside it. */}
          <div className="mt-4 hidden lg:block xl:grid xl:grid-cols-[minmax(0,1fr)_340px] xl:items-start xl:gap-4">
            <Card framed className="overflow-hidden">
              <table className="w-full text-sm">
                <thead className="bg-surface-alt text-xs text-text-muted">
                  <tr>
                    <th className="px-4 py-2.5 text-start font-medium">الحالة</th>
                    <th className="px-3 py-2.5 text-start font-medium">الطالب</th>
                    <th className="px-3 py-2.5 text-start font-medium">المرحلة</th>
                    <th className="px-3 py-2.5 text-start font-medium">العمر</th>
                    <th className="px-4 py-2.5 text-start font-medium">آخر إجراء</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-soft">
                  {paged.shown.map((c) => {
                    const last = c.events[c.events.length - 1];
                    return (
                      <tr
                        key={c.public_id}
                        onClick={() => setPreviewId(c.public_id)}
                        className={`cursor-pointer hover:bg-surface-alt ${preview?.public_id === c.public_id ? "xl:bg-primary-soft/40" : ""}`}
                      >
                        <td className="px-4 py-3">
                          <Link
                            to={`/cases/${c.public_id}`}
                            className="flex items-center gap-2 font-semibold text-text"
                          >
                            <KindTile kind={c.kind} small />
                            {c.title}
                          </Link>
                        </td>
                        <td className="px-3">
                          {c.student.full_name_ar}{" "}
                          <span className="text-xs text-text-muted" dir="ltr">
                            {c.student.university_number}
                          </span>
                        </td>
                        <td className="px-3">
                          <StatusBadge
                            status={c.status}
                            label={STATUS_LABELS[c.status] ?? c.status}
                          />
                        </td>
                        <td
                          className={`px-3 ${age(c.created_at) > 14 ? "font-semibold text-danger-strong" : ""}`}
                        >
                          {ageLabel(age(c.created_at))}
                        </td>
                        <td className="px-4 text-xs text-text-muted">
                          {last
                            ? `${last.note || EVENTS[last.kind] || last.kind} · ${when(last.at)}`
                            : "—"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </Card>
            {preview && (
              <aside className="hidden xl:sticky xl:top-20 xl:block" aria-label="معاينة الحالة">
                <Card className="p-4 text-sm">
                  <div className="flex items-start gap-2">
                    <KindTile kind={preview.kind} small />
                    <span className="min-w-0">
                      <b className="block text-text">{preview.title}</b>
                      <span className="text-xs text-text-muted">
                        {preview.student.full_name_ar} ·{" "}
                        <bdi>{preview.student.university_number}</bdi>
                      </span>
                    </span>
                  </div>
                  <dl className="mt-3 divide-y divide-border-soft">
                    {[
                      ["النوع", KIND[preview.kind as keyof typeof KIND]?.label ?? preview.kind],
                      ["المرحلة", STATUS_LABELS[preview.status] ?? preview.status],
                      ["العمر", ageLabel(age(preview.created_at))],
                    ].map(([k, v]) => (
                      <div key={k} className="flex justify-between gap-3 py-1.5">
                        <dt className="text-text-muted">{k}</dt>
                        <dd className="font-semibold text-text">{v}</dd>
                      </div>
                    ))}
                  </dl>
                  <ol className="mt-3 space-y-3 border-s border-border ps-4">
                    {preview.events.map((e, i) => (
                      <li key={i} className="relative">
                        <span
                          aria-hidden="true"
                          className="absolute -start-[1.4rem] top-1 size-3 rounded-full border-2 border-surface bg-primary"
                        />
                        <b className="block text-text">{EVENTS[e.kind] ?? e.kind}</b>
                        {e.note && <span className="block text-xs text-text-muted">{e.note}</span>}
                        <span className="text-xs text-text-muted">{when(e.at)}</span>
                      </li>
                    ))}
                  </ol>
                  <Link
                    to={`/cases/${preview.public_id}`}
                    className="mt-4 flex min-h-11 items-center justify-center rounded-md bg-primary font-semibold text-on-primary hover:bg-primary-hover"
                  >
                    فتح الحالة كاملة
                  </Link>
                </Card>
              </aside>
            )}
          </div>
        </>
      )}
      <Pager page={paged.page} count={paged.count} onPage={paged.setPage} />
    </PortalShell>
  );
}

export function KindTile({ kind, small }: { kind: string; small?: boolean }) {
  const k = KIND[kind as keyof typeof KIND];
  const tone =
    kind === "exam_misconduct"
      ? "bg-danger-soft text-danger-strong"
      : kind === "academic"
        ? "bg-warning-soft text-warning-strong"
        : "bg-info-soft text-info-strong";
  return (
    <span
      className={`grid shrink-0 place-items-center rounded-lg text-xs font-bold ${tone} ${small ? "size-7" : "size-11"}`}
    >
      {k?.short ?? "؟"}
    </span>
  );
}

/** Days a case has been open, with Arabic number agreement. */
function ageLabel(days: number): string {
  return days < 1 ? "اليوم" : count(days, N.day);
}
