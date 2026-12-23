import { useMutation, useQuery } from "@tanstack/react-query";
import { FileUp } from "lucide-react";
import { type FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router";

import { PortalShell } from "../../components/PortalShell";
import {
  Button,
  Card,
  CodeTile,
  EmptyState,
  Notice,
  SectionLabel,
  StatusBadge,
  STATUS_LABELS,
  problemMessage,
} from "../../components/ui";
import { api, ok, everyPage } from "../../lib/api";
import { useMe } from "../../lib/auth";
import { when, count, N, fileName } from "../../lib/format";
import { asForm, formData } from "../../lib/upload";
import { ALL, Pager, useServerPages } from "../../components/Pager";
import { Select } from "../../components/Select";
import { WhenEmpty } from "../../components/WhenEmpty";

/** Boards: ResultsOfficerHome (phone), DesktopResultsImport step 1 (desktop). */
export function ResultImports() {
  const me = useMe();
  const navigate = useNavigate();
  const scope = me.data?.capabilities?.["results.manage"];
  const collegeWide = !!scope?.everything;
  // A programme's head or supervisor uploads their programme's own file (owner, 2026-11-13).
  const programmeOnly = !collegeWide && !scope?.departments.length && !!scope?.programs?.length;

  const terms = useQuery({
    queryKey: ["terms"],
    queryFn: async () =>
      everyPage((page) => api.GET("/api/v1/terms", { params: { query: { ...ALL, page } } })),
  });
  const departments = useQuery({
    queryKey: ["departments"],
    queryFn: async () =>
      everyPage((page) => api.GET("/api/v1/departments", { params: { query: { ...ALL, page } } })),
  });
  // 10 per page from the server (docs: owner 2026-09-29).
  const batches = useServerPages(["result-imports"], async (page) =>
    ok(await api.GET("/api/v1/result-imports", { params: { query: { page } } })),
  );

  const programs = useQuery({
    queryKey: ["programs", "mine"],
    enabled: programmeOnly,
    queryFn: async () =>
      everyPage((page) => api.GET("/api/v1/programs", { params: { query: { ...ALL, page } } })),
  });
  const [term, setTerm] = useState("");
  const [department, setDepartment] = useState("");
  const [program, setProgram] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const currentTerm = terms.data?.find((t) => t.is_current);
  const allowedDepartments = (departments.data ?? []).filter(
    (d) => collegeWide || scope?.departments.includes(d.id),
  );

  const upload = useMutation({
    mutationFn: async () => {
      const body = formData({
        file,
        term: term || String(currentTerm?.id ?? ""),
        ...(programmeOnly
          ? { program: program || String(programs.data?.[0]?.id ?? "") }
          : {
              department:
                department || (collegeWide ? "" : String(allowedDepartments[0]?.id ?? "")),
            }),
      });
      const { data, error } = await api.POST("/api/v1/result-imports", {
        body: body as never,
        ...asForm,
      });
      if (!data) throw error;
      return data;
    },
    onSuccess: (batch) => navigate(`/result-imports/${batch.public_id}`),
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    upload.mutate();
  }

  return (
    <PortalShell title="رفع النتائج" subtitle="الرفع بملف جاهز فقط؛ لا تُدخل الدرجات يدويًا.">
      <div className="lg:grid lg:grid-cols-[minmax(0,1fr)_360px] lg:items-start lg:gap-6">
        <section className="order-last">
          <SectionLabel>رفع ملف نتائج (Excel / CSV)</SectionLabel>
          <Card className="p-4">
            <form onSubmit={submit} className="space-y-3">
              <label className="block text-sm">
                <span className="text-xs text-text-muted">الفصل</span>
                <Select
                  className="mt-1 block min-h-11 w-full rounded-md border border-border bg-surface px-3"
                  value={term || currentTerm?.id || ""}
                  onChange={(e) => setTerm(e.target.value)}
                >
                  {(terms.data ?? []).map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name_ar}
                    </option>
                  ))}
                </Select>
              </label>
              {programmeOnly ? (
                <label className="block text-sm">
                  <span className="text-xs text-text-muted">البرنامج</span>
                  <Select
                    className="mt-1 block min-h-11 w-full rounded-md border border-border bg-surface px-3"
                    value={program || programs.data?.[0]?.id || ""}
                    onChange={(e) => setProgram(e.target.value)}
                  >
                    {(programs.data ?? []).map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name_ar}
                      </option>
                    ))}
                  </Select>
                </label>
              ) : (
                <label className="block text-sm">
                  <span className="text-xs text-text-muted">القسم</span>
                  <Select
                    className="mt-1 block min-h-11 w-full rounded-md border border-border bg-surface px-3"
                    value={department}
                    onChange={(e) => setDepartment(e.target.value)}
                  >
                    {collegeWide && <option value="">كل الأقسام (الكلية)</option>}
                    {allowedDepartments.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name_ar}
                      </option>
                    ))}
                  </Select>
                </label>
              )}
              <label className="flex min-h-24 cursor-pointer flex-col items-center justify-center gap-1 rounded-md border-2 border-dashed border-border bg-surface-alt px-4 py-4 text-center text-sm text-text-muted hover:border-primary">
                <FileUp size={22} aria-hidden className="text-primary" />
                {file ? (
                  <span className="font-semibold text-text">{file.name}</span>
                ) : (
                  "اختر ملف .xlsx أو .csv"
                )}
                <span className="text-xs">
                  الأعمدة: رقم النظام، رمز المادة، الدرجة (والتقدير والحالة اختياريًا)
                </span>
                <input
                  type="file"
                  accept=".xlsx,.csv"
                  className="sr-only"
                  onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                />
              </label>
              {upload.isError && <Notice>{problemMessage(upload.error)}</Notice>}
              <Button type="submit" className="w-full" disabled={!file || upload.isPending}>
                {upload.isPending ? "جارٍ التحقق…" : "تحقق ومعاينة"}
              </Button>
            </form>
          </Card>
        </section>

        <section className="mt-6 lg:mt-0">
          <SectionLabel>الدفعات</SectionLabel>
          {!batches.items.length ? (
            <Card>
              <WhenEmpty of={batches.query}>
                <EmptyState icon={<FileUp size={24} aria-hidden />} title="لا دفعات بعد">
                  ارفع أول ملف نتائج.
                </EmptyState>
              </WhenEmpty>
            </Card>
          ) : (
            <>
              <Card className="divide-y divide-border-soft">
                {batches.items.map((b) => (
                  <Link
                    key={b.public_id}
                    to={`/result-imports/${b.public_id}`}
                    className="flex items-center gap-3 px-4 py-3 hover:bg-surface-alt"
                  >
                    <CodeTile top={b.department_name?.slice(0, 3) ?? "كل"} />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-semibold text-text">
                        {fileName(b.file_name)}
                      </p>
                      <p className="text-xs text-text-muted">
                        {b.program_name ? `${b.program_name} · ` : ""}
                        {b.term_name} · {count((b.summary as { rows?: number }).rows ?? 0, N.row)} ·{" "}
                        {b.uploaded_by} · {when(b.created_at)}
                      </p>
                    </div>
                    <StatusBadge status={b.status} label={STATUS_LABELS[b.status] ?? b.status} />
                  </Link>
                ))}
              </Card>
              <Pager page={batches.page} count={batches.count} onPage={batches.setPage} />
            </>
          )}
        </section>
      </div>
    </PortalShell>
  );
}
