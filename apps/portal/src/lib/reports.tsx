import { useMutation, useQuery } from "@tanstack/react-query";
import { FileDown, Printer } from "lucide-react";
import type { ReactNode } from "react";
import { Link, useNavigate } from "react-router";

import { Button, Card, Notice, problemMessage } from "../components/ui";
import { CountUp } from "../components/motion";
import { api, everyPage } from "./api";
import { count, N, fmtDate } from "./format";
import { ALL } from "../components/Pager";
import { Select } from "../components/Select";

/** Numbers: Arabic digits in prose, "—" when there is no data. */
export const num = (n: number | null | undefined, digits = 0) =>
  n == null ? "—" : n.toLocaleString("ar-u-nu-latn", { maximumFractionDigits: digits });
/** «المستخدمون · 40»; the title alone while the number is unknown. */
export const counted = (title: string, n: number | null | undefined) =>
  n == null ? title : `${title} · ${num(n)}`;
export const pct = (n: number | null | undefined) => (n == null ? "—" : `${num(n)}٪`);
export const days = (n: number | null | undefined) => count(n, N.day);

export const TEACHER_STATUS: Record<string, { label: string; tone: string }> = {
  below: { label: "تحت الحد", tone: "bg-danger-soft text-danger-strong" },
  warn: { label: "تنبيه", tone: "bg-warning-soft text-warning-strong" },
  ok: { label: "ضمن الحدود", tone: "bg-success-soft text-success-strong" },
  none: { label: "بلا مواد", tone: "bg-neutral-soft text-neutral-strong" },
};

export function TeacherStatus({ status }: { status: string }) {
  const s = TEACHER_STATUS[status] ?? TEACHER_STATUS.none!;
  return (
    <span
      className={`inline-flex shrink-0 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${s.tone}`}
    >
      {s.label}
    </span>
  );
}

export const TOPIC_LABEL: Record<string, string> = {
  grading: "تأخر التصحيح",
  uploads: "انتظام الرفع",
  live: "البث المباشر",
  replies: "الرد على الطلاب",
  other: "أخرى",
};

export const initials = (name: string) =>
  name
    .replace(/^(د|أ|م)\.\s*/, "")
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w.replace(/^ال(?=.)/, "")[0])
    .join(" ");

/**
 * The title of an 8-week upload chart, as its conclusion rather than the name of the measure
 * (design reference §16.3): «12 محاضرة في 8 أسابيع، 3 منها هذا الأسبوع».
 */
export function weeklyTitle(weeks: number[]): string {
  const total = weeks.reduce((n, v) => n + v, 0);
  if (!total) return "لا محاضرات مرفوعة في آخر 8 أسابيع";
  const latest = weeks[weeks.length - 1] ?? 0;
  return `${num(total)} محاضرة في آخر ${num(weeks.length)} أسابيع${latest ? `، ${num(latest)} منها هذا الأسبوع` : "، لا شيء هذا الأسبوع"}`;
}

/** A headline number with a caption and an optional comparison line. */
export function Kpi({
  value,
  label,
  note,
  tone,
}: {
  value: ReactNode;
  label: string;
  note?: ReactNode;
  tone?: "danger" | "success";
}) {
  return (
    // In a `tile-tints` row the tile takes its ground and ink from its place (docs/06 §2.7):
    // colour only tells neighbours apart, so a figure that needs attention says so in words.
    <Card className="bg-[var(--tile,var(--surface))] px-4 py-3">
      {/* A sentence («قبل دقيقة واحدة») reads as text, not as a headline figure. */}
      <p
        className={`font-bold text-[var(--tile-ink,var(--text))] ${typeof value === "string" && value.length > 8 ? "text-base leading-snug" : "text-2xl"}`}
      >
        {typeof value === "number" ? <CountUp value={value} format={(n) => num(n)} /> : value}
      </p>
      <p className="text-xs text-text-muted">{label}</p>
      {note != null && <p className="mt-1 text-xs text-text-muted">{note}</p>}
      {tone === "danger" && (
        <p className="mt-1.5">
          <span className="rounded-full bg-surface px-2 py-0.5 text-[11px] font-semibold text-danger-strong">
            يحتاج متابعة
          </span>
        </p>
      )}
    </Card>
  );
}

/** Difference against the previous period, signed and coloured when it matters. */
export function Delta({
  now,
  before,
  unit = "",
  better = "up",
}: {
  now: number | null | undefined;
  before: number | null | undefined;
  unit?: string;
  better?: "up" | "down";
}) {
  if (now == null || before == null) return null;
  const d = Math.round((now - before) * 10) / 10;
  if (d === 0) return <span>بلا تغيير</span>;
  const good = better === "up" ? d > 0 : d < 0;
  return (
    <span className={good ? "text-success-strong" : "text-danger-strong"}>
      <bdi>{`${d > 0 ? "+" : "−"}${num(Math.abs(d), 1)}${unit}`}</bdi>
    </span>
  );
}

/** Simple bar chart; the last bar is highlighted (current week / today). */
export function Bars({
  values,
  labels,
  caption,
}: {
  values: number[];
  labels?: string[];
  caption?: string;
}) {
  const max = Math.max(1, ...values);
  // Thirty days do not fit a number over every bar and a label under it: past 14 bars the
  // numbers go (the title says the total) and the labels thin out to about one in five.
  const dense = values.length > 14;
  const showLabel = (i: number) => !dense || i % 5 === 0 || i === values.length - 1;
  return (
    <figure>
      {/* Bars rise from their base in turn (motion.css .motion-bars). */}
      <div className="motion-bars flex h-32 items-end gap-1.5" dir="ltr">
        {values.map((v, i) => (
          <div key={i} className="flex flex-1 flex-col items-center gap-1">
            {!dense && <span className="text-[11px] text-text-muted">{num(v)}</span>}
            <div
              className={`motion-bar w-full rounded-t-sm ${i === values.length - 1 ? "bg-primary" : "bg-primary-soft"}`}
              style={{ height: `${Math.max(4, (v / max) * 96)}px`, ["--i" as string]: i }}
            />
            {labels && (
              <span className="h-4 text-[11px] text-text-muted">
                {showLabel(i) ? labels[i] : ""}
              </span>
            )}
          </div>
        ))}
      </div>
      {caption && <figcaption className="mt-2 text-xs text-text-muted">{caption}</figcaption>}
    </figure>
  );
}

/** CSV with a BOM so Excel opens Arabic correctly. */
export function downloadCsv(
  name: string,
  header: string[],
  rows: (string | number | null | undefined)[][],
) {
  const cell = (v: string | number | null | undefined) => {
    const s = v == null ? "" : String(v);
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const text = [header, ...rows].map((r) => r.map(cell).join(",")).join("\r\n");
  saveFile(`${name}.csv`, new Blob(["﻿", text], { type: "text/csv;charset=utf-8" }));
}

export function saveFile(name: string, content: Blob) {
  const url = URL.createObjectURL(content);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

type SnapshotBody = {
  kind: "department" | "teachers" | "admissions" | "affairs";
  term?: number;
  department?: number;
  cycle?: number;
  year?: number;
  notes?: string;
};

/** CSV + "PDF" (freeze a snapshot on the server, then open its print view). */
export function ExportBar({ onCsv, snapshot }: { onCsv?: () => void; snapshot: SnapshotBody }) {
  const navigate = useNavigate();
  const freeze = useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/v1/report-snapshots", {
        body: snapshot as never,
      });
      if (!data) throw error;
      return data.public_id;
    },
    onSuccess: (id) => navigate(`/print/report/${id}`),
  });
  return (
    <div className="flex flex-wrap items-center gap-2">
      {onCsv && (
        <Button size="sm" variant="secondary" onClick={onCsv}>
          <FileDown size={16} aria-hidden /> CSV
        </Button>
      )}
      <Button size="sm" onClick={() => freeze.mutate()} disabled={freeze.isPending}>
        <Printer size={16} aria-hidden /> تصدير PDF
      </Button>
      {freeze.isError && <Notice>{problemMessage(freeze.error)}</Notice>}
    </div>
  );
}

/** Past exports of a kind («تقارير سابقة»). */
export function PastReports({ kind }: { kind: SnapshotBody["kind"] }) {
  const list = useQuery({
    queryKey: ["report-snapshots", kind],
    queryFn: async () =>
      everyPage((page) =>
        api.GET("/api/v1/report-snapshots", { params: { query: { ...ALL, page, kind } } }),
      ),
  });
  if (!list.data?.length) return null;
  return (
    <Card className="divide-y divide-border-soft">
      <p className="px-4 py-2 text-xs font-semibold text-text-muted">تقارير سابقة</p>
      {list.data.slice(0, 6).map((s) => (
        <Link
          key={s.public_id}
          to={`/print/report/${s.public_id}`}
          className="flex items-center justify-between gap-3 px-4 py-2.5 text-sm hover:bg-surface-alt"
        >
          <span className="min-w-0 truncate">{s.title}</span>
          <span className="shrink-0 text-xs text-text-muted">{fmtDate(s.created_at)} · PDF</span>
        </Link>
      ))}
    </Card>
  );
}

/** Selects shared by the report pages. */
export function Picker<T extends { id: number }>({
  label,
  value,
  items,
  name,
  onChange,
  all,
}: {
  label: string;
  value: number | undefined;
  items: T[];
  name: (t: T) => string;
  onChange: (v: number | undefined) => void;
  all?: string;
}) {
  return (
    <label className="flex min-w-0 max-w-full items-center gap-2 text-xs text-text-muted">
      {label}
      <Select
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value ? Number(e.target.value) : undefined)}
        className="min-h-9 rounded-md border border-border bg-surface px-2 text-sm text-text"
      >
        {all && <option value="">{all}</option>}
        {items.map((t) => (
          <option key={t.id} value={t.id}>
            {name(t)}
          </option>
        ))}
      </Select>
    </label>
  );
}

export function useTerms() {
  return useQuery({
    queryKey: ["terms"],
    queryFn: async () =>
      everyPage((page) => api.GET("/api/v1/terms", { params: { query: { ...ALL, page } } })),
  });
}

export function useDepartments() {
  return useQuery({
    queryKey: ["departments"],
    queryFn: async () =>
      everyPage((page) => api.GET("/api/v1/departments", { params: { query: { ...ALL, page } } })),
  });
}
