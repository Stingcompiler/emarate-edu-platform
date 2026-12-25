import { fileName } from "../../lib/format";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { PortalShell } from "../../components/PortalShell";
import {
  Button,
  Card,
  Chip,
  Notice,
  StatusBadge,
  STATUS_LABELS,
  problemMessage,
} from "../../components/ui";
import { api, ok } from "../../lib/api";
import { useMe } from "../../lib/auth";
import { can } from "../../lib/nav";
import { num } from "../../lib/reports";
import { Pager, useServerPages } from "../../components/Pager";
import { useConfirm } from "../../components/Confirm";
import { useToast } from "../../components/Toast";
import { useOnce } from "../../lib/useOnce";

type Summary = { rows?: number; create?: number; error?: number; committed?: number };

/** The importer's column keys, as the file's own Arabic headers name them. */
const COLUMNS: Record<string, string> = {
  university_number: "رقم النظام",
  course_code: "رمز المادة",
  section: "الشعبة",
  score: "الدرجة",
  letter: "التقدير",
  status: "الحالة",
};

/** Board: DesktopResultsImport (steps 3–4). Phone: derived — the same steps as stacked cards. */
export function ResultImportDetail() {
  const confirm = useConfirm();
  const { id = "" } = useParams();
  const client = useQueryClient();
  const once = useOnce();
  const navigate = useNavigate();
  const [only, setOnly] = useState<"error" | "all">("all");
  const path = { params: { path: { public_id: id } } };

  const batch = useQuery({
    queryKey: ["result-imports", id],
    queryFn: async () => ok(await api.GET("/api/v1/result-imports/{public_id}", path)) ?? null,
  });
  // Paged by the server, 10 rows at a time — every row reachable, errors after row 10
  // included (review 2026-09-29, P4).
  const rows = useServerPages(["result-imports", id, "rows", only], async (page) =>
    ok(
      await api.GET("/api/v1/result-imports/{public_id}/rows", {
        params: {
          path: { public_id: id },
          query: { page, ...(only === "error" ? { action: "error" as const } : {}) },
        },
      }),
    ),
  );

  const toast = useToast();
  const me = useMe();
  const mayDelete = can(me.data, "results.delete");
  const act = useMutation({
    mutationFn: async (kind: "commit" | "publish" | "unpublish" | "delete") => {
      const call =
        kind === "delete"
          ? api.DELETE("/api/v1/result-imports/{public_id}", path)
          : api.POST(`/api/v1/result-imports/{public_id}/${kind}`, {
              ...path,
              ...(kind === "commit" ? { headers: once.header(id) } : {}),
            });
      const { error, response } = await call;
      if (!response.ok) throw error;
      return kind;
    },
    onSuccess: (kind) => {
      toast(
        {
          commit: "اعتُمدت النتائج",
          publish: "نُشرت النتائج للطلاب",
          unpublish: "أُلغي نشر النتائج",
          delete: "أُلغيت الدفعة",
        }[kind],
      );
      void client.invalidateQueries({ queryKey: ["result-imports"] });
      if (kind === "delete") navigate("/result-imports");
    },
  });

  const b = batch.data;
  const summary = (b?.summary ?? {}) as Summary;
  const committed = b && ["committed", "published", "unpublished"].includes(b.status);
  const steps = [
    { label: "اختيار الملف", done: true },
    { label: "مطابقة الأعمدة", done: true },
    { label: "التحقق والمعاينة", done: !!committed },
    { label: "الاعتماد والنشر", done: b?.status === "published" },
  ];

  return (
    <PortalShell
      title={b ? fileName(b.file_name) : "دفعة نتائج"}
      subtitle={
        b ? `${b.term_name} · ${b.program_name ?? b.department_name ?? "الكلية"}` : undefined
      }
      back={{ label: "رفع النتائج", to: "/result-imports" }}
    >
      {b && (
        <>
          <ol className="flex flex-wrap gap-x-5 gap-y-2 text-sm">
            {steps.map((s, i) => (
              <li key={s.label} className="flex items-center gap-2">
                <span
                  className={`grid size-6 place-items-center rounded-full text-xs font-bold ${s.done ? "bg-success text-white" : "bg-surface-alt text-text-muted"}`}
                >
                  {s.done ? (
                    <Check size={14} aria-hidden />
                  ) : (
                    (i + 1).toLocaleString("ar-u-nu-latn")
                  )}
                </span>
                <span className={s.done ? "text-text" : "text-text-muted"}>{s.label}</span>
              </li>
            ))}
          </ol>

          {/* From xl the verification summary and the actions sit beside the rows (board
              DesktopResultsImport); narrower screens keep them above. */}
          <div className="mt-4 xl:grid xl:grid-cols-[minmax(0,1fr)_320px] xl:items-start xl:gap-6">
            <aside className="xl:sticky xl:top-20 xl:col-start-2 xl:row-start-1">
              <Card className="flex flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3 text-sm xl:flex-col xl:items-start xl:gap-y-2.5">
                <StatusBadge status={b.status} label={STATUS_LABELS[b.status] ?? b.status} />
                <span>
                  الصفوف: <b>{summary.rows ?? 0}</b>
                </span>
                <span className="text-success-strong">
                  صالحة: <b>{summary.create ?? 0}</b>
                </span>
                <span className="text-danger-strong">
                  أخطاء: <b>{summary.error ?? 0}</b>
                </span>
                <span className="text-text-muted">
                  الأعمدة: {(b.detected_columns as string[]).map((c) => COLUMNS[c] ?? c).join("، ")}
                </span>
              </Card>

              <div className="mt-4 flex flex-wrap gap-2 xl:flex-col">
                {(b.status === "validated" || b.status === "has_errors") && (
                  <>
                    <Button
                      onClick={() => act.mutate("commit")}
                      disabled={act.isPending || !summary.create}
                    >
                      اعتماد النتائج الصالحة ({summary.create ?? 0})
                      {summary.error ? " — تُتخطّى الأخطاء" : ""}
                    </Button>
                    <Button
                      variant="secondary"
                      // Deleting a batch is not the supervisors' (results.delete; R73).
                      className={mayDelete ? "" : "hidden"}
                      onClick={async () =>
                        (await confirm({
                          title: "إلغاء الدفعة؟",
                          body: "يُحذف الملف ومعاينته؛ لا تتأثر أي نتيجة معتمدة.",
                          confirm: "إلغاء الدفعة",
                          cancel: "تراجع",
                        })) && act.mutate("delete")
                      }
                      disabled={act.isPending}
                    >
                      إلغاء الدفعة
                    </Button>
                  </>
                )}
                {(b.status === "committed" || b.status === "unpublished") && (
                  <Button onClick={() => act.mutate("publish")} disabled={act.isPending}>
                    نشر للطلاب
                  </Button>
                )}
                {b.status === "published" && (
                  <Button
                    variant="secondary"
                    onClick={async () =>
                      (await confirm({
                        title: "إلغاء نشر نتائج الدفعة؟",
                        body: "تختفي هذه النتائج من «نتائجي» عند الطلاب حتى تنشرها مجددًا.",
                        confirm: "إلغاء النشر",
                        cancel: "تراجع",
                      })) && act.mutate("unpublish")
                    }
                    disabled={act.isPending}
                  >
                    إلغاء النشر
                  </Button>
                )}
              </div>
              {act.isError && (
                <div className="mt-3">
                  <Notice>{problemMessage(act.error)}</Notice>
                </div>
              )}
            </aside>
            <section className="mt-6 min-w-0 xl:col-start-1 xl:row-start-1 xl:mt-0">
              {/* An approved batch's preview rows are gone (its results are in the record): say
                  so plainly instead of an empty table under «60 صالحة» (review 2026-10-02). */}
              {committed && !rows.query.isPending && !rows.items.length && only === "all" ? (
                <Card className="p-5 text-sm leading-relaxed">
                  <b className="block text-base text-text">
                    اعتُمدت الدفعة: سُجّلت{" "}
                    {num(summary.committed ?? summary.create ?? summary.rows ?? 0)} نتيجة في سجل
                    النتائج
                  </b>
                  <p className="mt-1 text-text-muted">
                    صفوف المعاينة تُحذف بعد الاعتماد؛ النتائج نفسها في السجل، ويُعدَّل أيٌّ منها
                    بطلب تعديل.
                  </p>
                  {can(me.data, "results.correct") && (
                    <Link
                      to="/results/search"
                      className="mt-3 inline-flex min-h-11 items-center font-semibold text-primary"
                    >
                      البحث في النتائج ←
                    </Link>
                  )}
                </Card>
              ) : (
                <>
                  <div className="flex items-center gap-2">
                    <h2 className="text-xs font-semibold text-text-muted">معاينة الصفوف</h2>
                    <Chip active={only === "all"} onClick={() => setOnly("all")}>
                      الكل
                    </Chip>
                    <Chip active={only === "error"} onClick={() => setOnly("error")}>
                      الأخطاء فقط ({summary.error ?? 0})
                    </Chip>
                  </div>
                  <Card className="mt-2 divide-y divide-border-soft overflow-hidden">
                    <div className="hidden grid-cols-[48px_140px_110px_70px_70px_minmax(0,1fr)] gap-3 bg-surface-alt px-4 py-2 text-xs text-text-muted lg:grid">
                      <span>#</span>
                      <span>رقم النظام</span>
                      <span>المادة</span>
                      <span>الدرجة</span>
                      <span>التقدير</span>
                      <span>الحالة</span>
                    </div>
                    {!rows.query.isPending && !rows.items.length && (
                      <p className="px-4 py-5 text-sm text-text-muted">
                        {only === "error"
                          ? "لا أخطاء في هذا الملف."
                          : "لا صفوف للمعاينة — نتائج الدفعة المعتمدة في سجل النتائج."}
                      </p>
                    )}
                    {rows.items.map((row) => {
                      const n = row.normalized as Record<string, string | null>;
                      const matched = row.action === "create";
                      return (
                        <div
                          key={row.row_no}
                          className="grid grid-cols-[40px_minmax(0,1fr)_auto] gap-x-3 gap-y-1 px-4 py-3 text-sm lg:grid-cols-[48px_140px_110px_70px_70px_minmax(0,1fr)] lg:items-center"
                        >
                          <span className="text-text-muted">{row.row_no}</span>
                          <span className="font-medium text-text" dir="ltr">
                            {n.university_number}
                          </span>
                          <span className="text-text-muted lg:text-text">{n.course_code}</span>
                          <span className="hidden lg:block">{n.score ?? "—"}</span>
                          <span className="hidden font-bold lg:block" dir="ltr">
                            {n.letter || "—"}
                          </span>
                          <span
                            className={`col-span-3 text-xs lg:col-span-1 ${matched ? "text-success-strong" : "text-danger-strong"}`}
                          >
                            {matched
                              ? `مطابق · ${n.score ?? ""} \u2066${n.letter ?? ""}\u2069`
                              : (row.errors as string[]).join(" · ")}
                          </span>
                        </div>
                      );
                    })}
                  </Card>
                  <Pager
                    page={rows.page}
                    count={rows.count}
                    onPage={rows.setPage}
                    label="صفحات الصفوف"
                  />
                </>
              )}
            </section>
          </div>
        </>
      )}
    </PortalShell>
  );
}
