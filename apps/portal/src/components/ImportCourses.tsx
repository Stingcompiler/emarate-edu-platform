import type { Schemas } from "@ecst/api";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { FileUp } from "lucide-react";
import { useRef, useState } from "react";
import { Link } from "react-router";

import { api } from "../lib/api";
import { levelSemester } from "../lib/format";
import { downloadCsv, num } from "../lib/reports";
import { asForm, formData } from "../lib/upload";
import { Button, Card, Chip, Notice, problemMessage } from "./ui";

type Result = Schemas["CourseImportResult"];
type Row = Schemas["CourseImportRow"];

// The importer's columns (backend academic/importer.py HEADERS); the first two are required, and
// a new course needs its semester.
const COLUMNS = ["رمز المادة", "اسم المادة", "الساعات", "المستوى", "الفصل الدراسي", "التخصص"];
const REQUIRED = ["رمز المادة", "اسم المادة", "الفصل الدراسي"];

const ACTION: Record<Row["action"], { one: string; tone: string }> = {
  error: { one: "خطأ", tone: "text-danger-strong" },
  create: { one: "إضافة", tone: "text-success-strong" },
  update: { one: "تعديل", tone: "text-info-strong" },
  skip: { one: "بلا تغيير", tone: "text-text-muted" },
};
const ORDER = ["error", "create", "update", "skip"] as const;

const FIELD: Record<string, string> = {
  name_ar: "الاسم",
  name_en: "الاسم بالإنجليزية",
  credit_hours: "الساعات",
  default_level: "المستوى",
  default_term_order: "فصل المستوى",
  tracks: "التخصص",
};

/** How many rows show before «اعرض الباقي». */
const FIRST = 20;

/**
 * A programme's courses from an Excel or CSV file (2026-12-25): the file is read and every row
 * says what it would do; nothing changes until «اعتماد», which applies exactly what was shown.
 */
export function ImportCourses({
  program,
  department,
  onClose,
}: {
  program: number;
  department: number;
  onClose: () => void;
}) {
  const client = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [filter, setFilter] = useState<Row["action"] | null>(null);
  const [more, setMore] = useState(false);
  const send = useMutation({
    mutationFn: async ({ file, digest }: { file: File; digest?: string }): Promise<Result> => {
      const { data, error } = await api.POST("/api/v1/courses/import", {
        body: formData({ program: String(program), file, digest }) as never,
        ...asForm,
      });
      if (!data) throw error;
      return data;
    },
    onSuccess: (result) => {
      if (!result.applied) return;
      void client.invalidateQueries({ queryKey: ["courses"] });
      void client.invalidateQueries({ queryKey: ["offerings"] });
    },
  });
  const choose = (chosen: File) => {
    setFile(chosen);
    setFilter(null);
    setMore(false);
    send.mutate({ file: chosen });
  };
  // While it is applied the preview stays on screen.
  const [preview, setPreview] = useState<Result | null>(null);
  const result = send.data ?? (send.isPending ? preview : null);
  const changes = result ? result.create + result.update : 0;
  const rows = result
    ? [...result.rows]
        .filter((r) => !filter || r.action === filter)
        .sort((a, b) => ORDER.indexOf(a.action) - ORDER.indexOf(b.action) || a.row_no - b.row_no)
    : [];
  const visible = more ? rows : rows.slice(0, FIRST);

  return (
    <Card className="divide-y divide-border-soft" data-import-courses>
      <div className="space-y-3 p-4 text-sm">
        <ul className="flex flex-wrap gap-1.5" aria-label="أعمدة الملف">
          {COLUMNS.map((c) => (
            <li
              key={c}
              className={`rounded-full px-2.5 py-1 text-xs ${REQUIRED.includes(c) ? "bg-primary-soft font-semibold text-primary-700" : "bg-surface-alt text-text-muted"}`}
            >
              {c}
              {REQUIRED.includes(c) ? " *" : ""}
            </li>
          ))}
        </ul>
        <p className="text-xs leading-relaxed text-text-muted">
          الفصل رقمه في الخطة (1 إلى 10). اترك «التخصص» فارغًا للمادة المشتركة. المادة الموجودة
          بالرمز نفسه تُعدَّل، والخلية الفارغة لا تمحو شيئًا.
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant={result ? "secondary" : "primary"}
            disabled={send.isPending}
            onClick={() => input.current?.click()}
          >
            <FileUp size={16} aria-hidden />
            {send.isPending ? "لحظة…" : result ? "اختيار ملف آخر" : "اختر ملف .xlsx أو .csv"}
          </Button>
          <Button variant="secondary" onClick={() => downloadCsv("courses-template", COLUMNS, [])}>
            تنزيل قالب فارغ
          </Button>
          <Button variant="secondary" onClick={onClose}>
            إغلاق
          </Button>
        </div>
        <input
          ref={input}
          type="file"
          accept=".xlsx,.csv"
          aria-label="ملف المواد"
          hidden
          onChange={(e) => {
            const chosen = e.target.files?.[0];
            e.target.value = ""; // the same file, corrected, can be chosen again
            if (chosen) choose(chosen);
          }}
        />
        {send.isError && <Notice>{problemMessage(send.error)}</Notice>}
        {result?.applied && (
          <Notice tone="success">
            اعتُمد الملف: أُضيفت {num(result.create)} وعُدّلت {num(result.update)}.{" "}
            <Link
              to={`/department/courses?department=${department}&program=${program}`}
              className="font-semibold underline"
            >
              افتحها في هذا الفصل
            </Link>
          </Notice>
        )}
      </div>
      {result && !result.applied && (
        <>
          <div className="flex flex-wrap items-center gap-2 p-4">
            {ORDER.filter((a) => result[a] > 0).map((a) => (
              <Chip
                key={a}
                active={filter === a}
                onClick={() => setFilter(filter === a ? null : a)}
              >
                {ACTION[a].one} {num(result[a])}
              </Chip>
            ))}
          </div>
          {!result.rows.length && (
            <p className="px-4 py-4 text-sm text-text-muted">لا صفوف في الملف تحت العناوين.</p>
          )}
          {visible.map((r) => (
            <div key={r.row_no} className="flex items-start gap-3 px-4 py-3 text-sm">
              <span className="min-w-0 flex-1">
                <span className="block font-bold text-text">
                  {r.name_ar || "بلا اسم"}{" "}
                  <bdi className="font-normal text-text-muted">{r.code}</bdi>
                </span>
                <span className="block text-xs text-text-muted">
                  صف {num(r.row_no)}
                  {r.level != null &&
                    r.semester != null &&
                    ` · ${levelSemester(r.level, r.semester)}`}
                  {r.credit_hours != null && ` · الساعات: ${num(r.credit_hours)}`}
                  {r.tracks.length > 0 && ` · تخصص ${r.tracks.join(" و")}`}
                  {r.stopped && " · موقوفة، وتبقى كذلك"}
                </span>
                {r.changes.map((c) => (
                  <span key={c.field} className="block text-xs text-text">
                    {FIELD[c.field] ?? c.field}: {c.old || "فارغ"} ← {c.new || "فارغ"}
                  </span>
                ))}
                {r.errors.map((e) => (
                  <span key={e} className="block text-xs text-danger-strong">
                    {e}
                  </span>
                ))}
              </span>
              <span className={`shrink-0 text-xs font-semibold ${ACTION[r.action].tone}`}>
                {ACTION[r.action].one}
              </span>
            </div>
          ))}
          <div className="flex flex-wrap items-center gap-2 p-4">
            {changes > 0 && (
              <Button
                disabled={send.isPending || !file}
                onClick={() => {
                  setPreview(result);
                  send.mutate({ file: file!, digest: result.digest });
                }}
              >
                {send.isPending ? "لحظة…" : `اعتماد (${num(changes)})`}
              </Button>
            )}
            {rows.length > visible.length && (
              <Button variant="secondary" onClick={() => setMore(true)}>
                اعرض الباقي ({num(rows.length - visible.length)})
              </Button>
            )}
            <span className="text-xs text-text-muted">
              {changes === 0
                ? "لا شيء يُعتمد من هذا الملف."
                : result.error > 0
                  ? `الصفوف الخاطئة (${num(result.error)}) لا تُعتمد. صححها في الملف وارفعه من جديد.`
                  : "لم يتغير شيء بعد."}
            </span>
          </div>
        </>
      )}
    </Card>
  );
}
