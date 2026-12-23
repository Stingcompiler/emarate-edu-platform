import { FileCheck, FolderOpen, ListTodo, Zap } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { Panel } from "../../components/dashboard";
import { PortalShell } from "../../components/PortalShell";
import { ActionLinks, Avatar, ListStatus } from "../../components/ui";
import { api, ok, everyPage } from "../../lib/api";
import { useMe } from "../../lib/auth";
import { when, count, N } from "../../lib/format";
import { counted, num } from "../../lib/reports";
import { Inbox, inboxState } from "./Inbox";
import { ALL } from "../../components/Pager";

const KIND: Record<string, string> = {
  academic: "أك",
  conduct: "سل",
  exam_misconduct: "غش",
  welfare: "اج",
};

/** Board: StudentAffairsHome (phone); desktop derived — actions and acknowledgements beside open cases. */
export function AffairsHome() {
  const me = useMe();
  const reports = useQuery({
    queryKey: ["misconduct-reports", "new"],
    queryFn: async () =>
      everyPage((page) =>
        api.GET("/api/v1/misconduct-reports", {
          params: { query: { ...ALL, page, status: "new" } },
        }),
      ),
  });
  const open = useQuery({
    queryKey: ["cases", "open"],
    queryFn: async () =>
      ok(await api.GET("/api/v1/cases", { params: { query: { status: "open", page_size: 8 } } })) ??
      null,
  });
  // Counted by the server: the oldest cases are the last ones of the list.
  const stale = useQuery({
    queryKey: ["cases", "open", "stale"],
    queryFn: async () => {
      const created_at__lt = new Date(Date.now() - 14 * 86_400_000).toISOString();
      return (
        ok(
          await api.GET("/api/v1/cases", {
            params: { query: { status: "open", created_at__lt, page_size: 1 } },
          }),
        )?.count ?? 0
      );
    },
  });
  const drafts = useQuery({
    queryKey: ["regulations", "draft"],
    queryFn: async () =>
      everyPage((page) =>
        api.GET("/api/v1/regulations", { params: { query: { ...ALL, page, status: "draft" } } }),
      ),
  });
  const required = useQuery({
    queryKey: ["regulations", "required"],
    queryFn: async () =>
      everyPage((page) =>
        api.GET("/api/v1/regulations", {
          params: { query: { ...ALL, page, status: "published", requires_acknowledgement: true } },
        }),
      ),
  });
  const affairs = useQuery({
    queryKey: ["reports", "affairs", "home"],
    queryFn: async () => ok(await api.GET("/api/v1/reports/affairs")) ?? null,
  });
  const cases = open.data?.results ?? [];
  const students = affairs.data?.students ?? 0;
  return (
    <PortalShell
      title="شؤون الطلاب"
      subtitle={`${me.data?.full_name_ar ?? ""} · اللوائح والحالات · ${count(students, N.student)}`}
    >
      <div className="lg:grid lg:grid-cols-[minmax(0,1fr)_380px] lg:items-start lg:gap-6">
        <div className="space-y-4">
          <Inbox
            title="يحتاج إجراءً"
            icon={ListTodo}
            {...inboxState(reports, stale, drafts)}
            items={[
              {
                n: reports.data?.length ?? 0,
                title: "بلاغات غش جديدة من الأساتذة",
                to: "/cases",
                tone: "danger",
              },
              { n: stale.data ?? 0, title: "حالات مفتوحة تجاوزت 14 يومًا", to: "/cases" },
              {
                n: drafts.data?.length ?? 0,
                title: "لوائح في المسودة",
                meta: (drafts.data ?? []).map((r) => r.title).join(" · "),
                to: "/regulations",
                tone: "info",
              },
            ]}
          />
          {(required.data ?? []).map((r) => {
            const pct = students ? Math.round((100 * r.acknowledgements_count) / students) : 0;
            return (
              <Panel key={r.public_id} title={`الإقرارات — ${r.title}`} icon={FileCheck}>
                <div className="px-4 py-3">
                  <div className="flex items-center justify-end text-sm">
                    <span className="font-bold">{num(pct)}٪</span>
                  </div>
                  <div className="mt-2 h-2 overflow-hidden rounded-full bg-surface-alt">
                    <div className="motion-grow h-full bg-primary" style={{ width: `${pct}%` }} />
                  </div>
                  <p className="mt-2 text-xs text-text-muted">
                    أقرّ {num(r.acknowledgements_count)} من {num(students)} ·{" "}
                    {num(Math.max(0, students - r.acknowledgements_count))} لم يقرّوا
                  </p>
                </div>
              </Panel>
            );
          })}
          <ActionLinks
            title="الإجراءات"
            icon={Zap}
            items={[
              { to: "/regulations/new", label: "نشر لائحة أو ضابط" },
              { to: "/notifications/new", label: "إشعار تنظيمي للطلاب" },
              { to: "/cases/new", label: "فتح حالة جديدة" },
            ]}
          />
        </div>
        <aside className="mt-6 lg:mt-0">
          <Panel title={counted("الحالات المفتوحة", open.data?.count)} icon={FolderOpen}>
            {cases.map((c) => (
              <Link
                key={c.public_id}
                to={`/cases/${c.public_id}`}
                className="flex items-center gap-3 px-4 py-3 hover:bg-surface-alt"
              >
                <Avatar text={KIND[c.kind] ?? "؟"} tone="warning" />
                <span className="min-w-0">
                  <b className="block truncate text-sm text-text">{c.title}</b>
                  <span className="text-xs text-text-muted">فُتحت {when(c.created_at)}</span>
                </span>
              </Link>
            ))}
            <ListStatus
              hasItems={cases.length > 0}
              loading={open.isLoading}
              failed={open.isError}
              onRetry={() => void open.refetch()}
              empty="لا حالات مفتوحة."
            />
          </Panel>
        </aside>
      </div>
    </PortalShell>
  );
}
