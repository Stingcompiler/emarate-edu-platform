import { Files, ListTodo, SlidersHorizontal, Zap } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { Panel } from "../../components/dashboard";
import { PortalShell } from "../../components/PortalShell";
import { ActionLinks, StatusBadge, STATUS_LABELS } from "../../components/ui";
import { api, ok } from "../../lib/api";
import { useMe } from "../../lib/auth";
import { when, fileName } from "../../lib/format";
import { num } from "../../lib/reports";
import { Inbox, inboxState } from "./Inbox";
import { ALL } from "../../components/Pager";
import { WhenEmpty } from "../../components/WhenEmpty";

/** Board: ResultsOfficerHome (phone); desktop derived — actions and batches beside display settings. */
export function ResultsHome() {
  const me = useMe();
  const batches = useQuery({
    queryKey: ["result-imports", "home"],
    queryFn: async () =>
      ok(await api.GET("/api/v1/result-imports", { params: { query: { page_size: 20 } } }))
        ?.results ?? [],
  });
  // What waits is counted by the server, status by status: a batch that waits longer than the
  // twenty newest is still counted (audit 2026-12-21).
  const waiting = (status: "has_errors" | "validated" | "committed", page_size: number) => ({
    queryKey: ["result-imports", "home", status],
    queryFn: async () =>
      ok(await api.GET("/api/v1/result-imports", { params: { query: { status, page_size } } })) ??
      null,
  });
  const faulty = useQuery(waiting("has_errors", 5));
  const ready = useQuery(waiting("validated", 1));
  const unpublished = useQuery(waiting("committed", 1));
  const corrections = useQuery({
    queryKey: ["result-corrections", "pending"],
    queryFn: async () =>
      ok(
        await api.GET("/api/v1/result-corrections", {
          params: { query: { ...ALL, status: "pending" } },
        }),
      )?.count ?? 0,
  });
  const display = useQuery({
    queryKey: ["results", "settings"],
    queryFn: async () => ok(await api.GET("/api/v1/results/settings")) ?? null,
  });
  const list = batches.data ?? [];
  const d = display.data;
  const fields = d
    ? [d.show_score, d.show_letter, d.show_points, d.show_gpa].filter(Boolean).length
    : 0;
  return (
    <PortalShell
      title="النتائج"
      subtitle={`${me.data?.full_name_ar ?? ""} · مسؤول النتائج · الرفع بملف جاهز فقط`}
    >
      <div className="lg:grid lg:grid-cols-[minmax(0,1fr)_340px] lg:items-start lg:gap-6">
        <div className="space-y-4">
          <Inbox
            title="يحتاج إجراءً"
            icon={ListTodo}
            {...inboxState(faulty, ready, unpublished, corrections)}
            items={[
              {
                n: faulty.data?.count ?? 0,
                title: "دفعات بها أخطاء",
                meta: (faulty.data?.results ?? []).map((b) => fileName(b.file_name)).join(" · "),
                to: "/result-imports",
                tone: "danger",
              },
              {
                n: ready.data?.count ?? 0,
                title: "دفعات جاهزة للاعتماد",
                to: "/result-imports",
              },
              {
                n: unpublished.data?.count ?? 0,
                title: "دفعات معتمدة بانتظار النشر",
                to: "/result-imports",
                tone: "info",
              },
              {
                n: corrections.data ?? 0,
                title: "طلبات تعديل بانتظار موافقة أمين الشؤون العلمية",
                to: "/result-corrections",
                tone: "info",
              },
            ]}
          />
          <ActionLinks
            title="الإجراءات"
            icon={Zap}
            items={[
              { to: "/result-imports", label: "رفع ملف نتائج", hint: "ملف جاهز فقط" },
              { to: "/results/search", label: "بحث نتيجة" },
              { to: "/results/settings", label: "إعدادات العرض" },
            ]}
          />
          <Panel title="الدفعات" icon={Files}>
            {list.map((b) => (
              <Link
                key={b.public_id}
                to={`/result-imports/${b.public_id}`}
                className="flex items-center gap-3 px-4 py-3 hover:bg-surface-alt"
              >
                <span className="min-w-0 flex-1">
                  <b className="block truncate text-sm text-text">{fileName(b.file_name)}</b>
                  <span className="text-xs text-text-muted">
                    {b.program_name || b.department_name || "الكلية"} · {b.term_name} ·{" "}
                    {b.uploaded_by} · {when(b.created_at)}
                  </span>
                </span>
                <StatusBadge status={b.status} label={STATUS_LABELS[b.status] ?? b.status} />
              </Link>
            ))}
            {!list.length && (
              <WhenEmpty of={batches}>
                <p className="px-4 py-4 text-sm text-text-muted">لا دفعات بعد.</p>
              </WhenEmpty>
            )}
          </Panel>
        </div>
        <aside className="mt-6 space-y-4 lg:mt-0">
          <Panel
            title="إعدادات العرض"
            icon={SlidersHorizontal}
            more={{ label: "تعديل", to: "/results/settings" }}
          >
            <p className="flex justify-between px-4 py-2.5 text-sm">
              <span className="text-text-muted">الحقول الظاهرة</span>
              <b>
                {num(fields)}/{num(4)}
              </b>
            </p>
            <p className="flex justify-between px-4 py-2.5 text-sm">
              <span className="text-text-muted">السجل السابق</span>
              <b>{d?.history_open ? "مفتوح" : "مغلق"}</b>
            </p>
            {d?.notice_text && (
              <p className="px-4 py-2.5 text-xs text-text-muted">{d.notice_text}</p>
            )}
          </Panel>
        </aside>
      </div>
    </PortalShell>
  );
}
