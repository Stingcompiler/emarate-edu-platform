import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router";

import { api, ok } from "../../lib/api";
import { num } from "../../lib/reports";
import { PrintLayout, PrintTable } from "./PrintLayout";
import { count, N, fmtDate, programTrack } from "../../lib/format";
import { ZONE } from "../../lib/time";

/** Official transcript for results staff (board StudentTranscript's «سجل أكاديمي رسمي PDF»). */
export function PrintTranscript() {
  const { number = "" } = useParams();
  const t = useQuery({
    queryKey: ["transcript", number],
    queryFn: async () =>
      ok(
        await api.GET("/api/v1/transcripts/{university_number}", {
          params: { path: { university_number: number } },
        }),
      ) ?? null,
  });
  const d = t.data;
  if (!d)
    return (
      <p className="p-8 text-center text-sm text-text-muted">
        {t.isLoading ? "…" : "لا سجل بهذا الرقم."}
      </p>
    );
  return (
    <PrintLayout
      title="السجل الأكاديمي"
      meta={
        <>
          <p>أُصدر {fmtDate(d.issued_at)}</p>
          <p>
            رقم النظام <bdi className="font-semibold">{d.university_number}</bdi>
          </p>
        </>
      }
      footer="هذا السجل يعرض النتائج المعتمدة والمنشورة فقط. أي كشط أو تعديل يلغيه."
    >
      <div className="grid gap-x-6 gap-y-1 sm:grid-cols-2 print:grid-cols-2">
        <p>
          <span className="text-n600">الاسم: </span>
          <b>{d.full_name_ar}</b>
          {d.full_name_en && (
            <span dir="ltr" className="ms-2 text-n600">
              {d.full_name_en}
            </span>
          )}
        </p>
        <p>
          <span className="text-n600">البرنامج: </span>
          {programTrack(d.program, d.track)}
        </p>
        <p>
          <span className="text-n600">القسم: </span>
          {d.department}
        </p>
        <p>
          <span className="text-n600">المستوى: </span>
          {num(d.level)} · {d.status}
        </p>
      </div>
      <div className="flex flex-wrap gap-x-6 gap-y-1 rounded-sm bg-n50 p-3">
        <p>
          المعدل التراكمي{" "}
          <b className="text-lg" dir="ltr">
            {d.cumulative_gpa ?? "—"}
          </b>
        </p>
        <p>
          الساعات المجتازة <b className="text-lg">{num(d.earned_hours)}</b>
        </p>
      </div>
      {d.terms.map((term) => (
        <section key={term.term} className="break-inside-avoid">
          <h2 className="mb-1 flex justify-between font-bold">
            <span>
              {term.term} · {count(term.credit_hours, N.hour)}
            </span>
            <span dir="ltr">{term.gpa ?? "—"}</span>
          </h2>
          <PrintTable
            head={["الرمز", "المقرر", "الساعات", "الدرجة", "التقدير", "النقاط", "الحالة"]}
            rows={term.results.map((r) => [
              <bdi key="c">{r.course_code}</bdi>,
              r.course_name,
              num(r.credit_hours),
              r.score ?? "—",
              <bdi key="l">{r.letter || "—"}</bdi>,
              <bdi key="p">{r.grade_points}</bdi>,
              r.status,
            ])}
          />
        </section>
      ))}
      {!d.terms.length && <p className="text-n600">لا نتائج منشورة.</p>}
    </PrintLayout>
  );
}

/** The signed-in student's own record, as the results officer allows it (/me/results). */
export function PrintMyResults() {
  const r = useQuery({
    queryKey: ["me", "results"],
    queryFn: async () => ok(await api.GET("/api/v1/me/results")) ?? null,
  });
  const d = r.data;
  if (!d)
    return (
      <p className="p-8 text-center text-sm text-text-muted">{r.isLoading ? "…" : "لا نتائج."}</p>
    );
  return (
    <PrintLayout
      title="كشف النتائج"
      meta={<p>طُبع {new Date().toLocaleDateString("ar-u-nu-latn", { timeZone: ZONE })}</p>}
      footer="نسخة للاطلاع — السجل الرسمي يصدر من مسؤول النتائج."
    >
      {d.cumulative_gpa && (
        <p className="rounded-sm bg-n50 p-3">
          المعدل التراكمي{" "}
          <b dir="ltr" className="text-lg">
            {d.cumulative_gpa}
          </b>
        </p>
      )}
      {d.terms.map((term) => (
        <section key={term.term} className="break-inside-avoid">
          <h2 className="mb-1 flex justify-between font-bold">
            <span>
              {term.term_name} · {count(term.credit_hours, N.hour)}
            </span>
            <span dir="ltr">{term.gpa ?? ""}</span>
          </h2>
          <PrintTable
            head={[
              "الرمز",
              "المقرر",
              "الساعات",
              ...(d.show.score ? ["الدرجة"] : []),
              ...(d.show.letter ? ["التقدير"] : []),
              ...(d.show.points ? ["النقاط"] : []),
            ]}
            rows={term.results.map((x) => [
              <bdi key="c">{x.course_code}</bdi>,
              x.course_name,
              num(x.credit_hours),
              ...(d.show.score ? [x.score ?? "—"] : []),
              ...(d.show.letter ? [<bdi key="l">{x.letter ?? "—"}</bdi>] : []),
              ...(d.show.points ? [<bdi key="p">{x.grade_points ?? "—"}</bdi>] : []),
            ])}
          />
        </section>
      ))}
    </PrintLayout>
  );
}
