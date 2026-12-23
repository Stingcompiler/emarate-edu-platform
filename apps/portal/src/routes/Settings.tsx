import type { Schemas } from "@ecst/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BellRing, LogOut } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router";

import { PortalShell } from "../components/PortalShell";
import { Segmented } from "../components/motion";
import {
  Avatar,
  Button,
  Card,
  Field,
  Notice,
  SectionLabel,
  Switch,
  WithSide,
  problemMessage,
} from "../components/ui";
import { OtpInput } from "../components/OtpInput";
import { SemesterDialog } from "../components/SemesterDialog";
import { placeOf } from "../components/SemesterPicker";
import { planSemester } from "../lib/format";
import { api, ok } from "../lib/api";
import { initials } from "../lib/reports";
import { formData, postWithProgress } from "../lib/upload";
import { type Upload as UploadItem, UploadStatus } from "../components/UploadStatus";
import { hasRole, useMe, useSignOut } from "../lib/auth";
import { disablePush, enablePush, pushState, type PushState } from "../lib/push";
import { type Density, useDensity } from "../lib/density";
import { type Theme, useTheme } from "../lib/theme";
import { Select } from "../components/Select";
import { useToast } from "../components/Toast";
import { useUnsavedChanges } from "../lib/useUnsavedChanges";

type Preference = Schemas["Preference"];

const LABELS: Record<Preference["category"], string> = {
  course: "المواد: المحاضرات والواجبات والتصحيح",
  college: "إعلانات الكلية والقسم",
  results: "النتائج",
  account: "الحساب والتسجيل",
  hr: "الموارد البشرية",
  ops: "تنبيهات تشغيل المنصة (الأعطال وامتلاء القرص)",
};
const CHANNELS = [
  { key: "inapp", label: "داخل التطبيق" },
  { key: "push", label: "Push" },
  { key: "email", label: "بريد" },
] as const;

/** Board: StudentSettings / StaffSettings (phone). Desktop: no board — same sections, wider (docs/06 §9). */
export function Settings() {
  const me = useMe();
  const client = useQueryClient();
  const navigate = useNavigate();
  const signOut = useSignOut();
  const staff = hasRole(me.data, "teacher", "ta");

  const prefs = useQuery({
    queryKey: ["notifications", "preferences"],
    queryFn: async () => ok(await api.GET("/api/v1/notifications/preferences")) ?? [],
  });
  const save = useMutation({
    mutationFn: async (rows: Preference[]) => {
      const { data } = await api.PUT("/api/v1/notifications/preferences", { body: rows });
      return data ?? rows;
    },
    onMutate: (rows) => client.setQueryData(["notifications", "preferences"], rows),
    onSuccess: (rows) => client.setQueryData(["notifications", "preferences"], rows),
  });

  const rows = (prefs.data ?? []).filter((p) => p.category !== "hr" || staff);

  function toggle(category: Preference["category"], channel: "inapp" | "push" | "email") {
    const next = (prefs.data ?? []).map((p) =>
      p.category === category ? { ...p, [channel]: !p[channel] } : p,
    );
    save.mutate(next);
  }

  return (
    <PortalShell title="الإعدادات">
      <WithSide
        side={
          <div>
            <SectionLabel>المظهر</SectionLabel>
            {/* Four modes: on phones the switch takes its own line, so it fits with larger text. */}
            <Card className="flex min-h-14 flex-col items-stretch gap-2 px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:py-2">
              <span className="text-sm font-medium text-text">المظهر</span>
              <ThemeSwitch />
            </Card>
            {/* Only on large screens, where the student and results lists can be tighter. */}
            <Card className="mt-3 hidden min-h-14 items-center justify-between gap-3 px-4 py-2 lg:flex">
              <span className="text-sm font-medium text-text">كثافة القوائم</span>
              <DensitySwitch />
            </Card>

            <SectionLabel>الحساب</SectionLabel>
            {me.data?.student ? (
              <MyDetails />
            ) : (
              <Card className="divide-y divide-border-soft">
                <PhotoRow />
                <MyName />
                <p className="px-4 py-3 text-sm text-text-muted" dir="ltr">
                  {me.data?.email}
                </p>
              </Card>
            )}
            <Link
              to="/change-password"
              className="mt-3 flex min-h-11 w-full items-center justify-center rounded-md border border-border bg-surface px-4 text-sm font-semibold text-text hover:bg-surface-alt"
            >
              تغيير كلمة المرور
            </Link>
            <Button
              variant="secondary"
              className="mt-4 w-full text-danger-strong lg:hidden"
              onClick={async () => {
                await signOut();
                navigate("/login", { replace: true });
              }}
            >
              <LogOut size={18} aria-hidden className="rtl:-scale-x-100" />
              تسجيل الخروج
            </Button>
          </div>
        }
      >
        <PushCard />
        {/* TEMPORARY (plan 2026-11-12, phase 2): reachable from inside the installed app. */}
        {hasRole(me.data, "system_admin") && (
          <Link
            to="/link-test"
            className="card-soft block px-4 py-3 text-sm font-semibold text-primary hover:bg-surface-alt"
          >
            تجربة روابط الموقع من التطبيق المثبّت (مؤقت)
          </Link>
        )}
        {/* Any staff member — whoever holds a role other than student — may choose to appear on
            the site (owner, 2026-11-09: the administration too): a teacher on their department's
            page, anyone the site team placed on «الكوادر». A teaching assistant who also studies
            is staff (plan 2026-11-10, K2); a student alone never. */}
        {me.data?.roles.some((r) => r.role !== "student") && (
          <PublicProfileCard teaches={hasRole(me.data, "teacher", "ta", "department_manager")} />
        )}

        <SectionLabel>الإشعارات — لكل فئة قنواتها</SectionLabel>
        {/* Phones: one row per category with its channels as labelled switches (no table). */}
        <Card className="divide-y divide-border-soft sm:hidden">
          {rows.map((row) => (
            <div key={row.category} className="px-4 py-3">
              <p className="text-sm font-medium text-text">{LABELS[row.category]}</p>
              <div className="mt-2 flex flex-wrap gap-2">
                {CHANNELS.map((c) => (
                  <button
                    key={c.key}
                    type="button"
                    role="switch"
                    aria-checked={row[c.key]}
                    aria-label={`${LABELS[row.category]} — ${c.label}`}
                    onClick={() => toggle(row.category, c.key)}
                    className={`inline-flex min-h-11 items-center gap-2 rounded-full border px-3 text-xs font-semibold ${
                      row[c.key]
                        ? "border-primary bg-primary-soft text-primary-700"
                        : "border-border text-text-muted"
                    }`}
                  >
                    <span
                      aria-hidden
                      className={`size-3 rounded-full border-2 ${row[c.key] ? "border-primary bg-primary" : "border-control-off"}`}
                    />
                    {c.label}
                  </button>
                ))}
              </div>
            </div>
          ))}
        </Card>
        <Card framed className="hidden overflow-hidden sm:block">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border-soft text-xs text-text-muted">
                <th scope="col" className="px-4 py-2.5 text-start font-medium">
                  الفئة
                </th>
                {CHANNELS.map((c) => (
                  <th
                    key={c.key}
                    scope="col"
                    className="w-16 px-1 py-2.5 text-center font-medium sm:w-24"
                  >
                    {c.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-border-soft">
              {rows.map((row) => (
                <tr key={row.category}>
                  <th scope="row" className="px-4 py-3 text-start font-medium text-text">
                    {LABELS[row.category]}
                  </th>
                  {CHANNELS.map((c) => (
                    <td key={c.key} className="px-1 text-center">
                      <Dot
                        on={row[c.key]}
                        label={`${LABELS[row.category]} — ${c.label}`}
                        onClick={() => toggle(row.category, c.key)}
                      />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      </WithSide>
    </PortalShell>
  );
}

function Dot({ on, label, onClick }: { on: boolean; label: string; onClick: () => void }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      aria-label={label}
      onClick={onClick}
      className="inline-grid size-11 place-items-center"
    >
      <span
        className={`size-5 rounded-full border-2 ${on ? "border-primary bg-primary" : "border-control-off bg-transparent"}`}
      />
    </button>
  );
}

function DensitySwitch() {
  const { density, set } = useDensity();
  const options: { key: Density; label: string }[] = [
    { key: "comfortable", label: "مريحة" },
    { key: "compact", label: "مدمجة" },
  ];
  return <Segmented label="كثافة القوائم" options={options} value={density} onChange={set} />;
}

function ThemeSwitch() {
  const { theme, set } = useTheme();
  const options: { key: Theme; label: string }[] = [
    { key: "light", label: "فاتح" },
    { key: "warm", label: "دافئ" },
    { key: "dark", label: "داكن" },
    { key: "system", label: "النظام" },
  ];
  return (
    <Segmented
      label="المظهر"
      options={options}
      value={theme}
      // The new mode spreads from the option just pressed (lib/theme.ts reveal).
      onChange={(next) => set(next, document.activeElement)}
      className="w-full sm:w-auto"
    />
  );
}

const PUSH_TEXT: Record<PushState, string> = {
  on: "تصلك الإشعارات على هذا الجهاز حتى والتطبيق مغلق.",
  off: "فعّلها لتصلك الإشعارات فور إرسالها.",
  denied: "رفضت الإذن سابقًا. فعّله من إعدادات المتصفح لهذا الموقع.",
  "needs-install": "على iPhone تعمل الإشعارات بعد تثبيت التطبيق على الشاشة الرئيسية.",
  unsupported: "هذا المتصفح لا يدعم الإشعارات الفورية.",
};

/**
 * The member's own choice to appear on their department's page of the college site (owner
 * decision 2026-09-30): off until they turn it on, with the title shown beside the name.
 */
function PublicProfileCard({ teaches }: { teaches: boolean }) {
  const client = useQueryClient();
  const profile = useQuery({
    queryKey: ["me", "public-profile"],
    queryFn: async () => ok(await api.GET("/api/v1/me/public-profile")) ?? null,
  });
  const [draft, setDraft] = useState({
    full_name_en: "",
    academic_title_ar: "",
    academic_title_en: "",
    research_interests: "",
  });
  useEffect(() => {
    const p = profile.data;
    if (p)
      setDraft({
        full_name_en: p.full_name_en ?? "",
        academic_title_ar: p.academic_title_ar ?? "",
        academic_title_en: p.academic_title_en ?? "",
        research_interests: p.research_interests ?? "",
      });
  }, [profile.data]);
  const save = useMutation({
    mutationFn: async (body: Partial<Schemas["PublicProfile"]>) => {
      const { data, error } = await api.PATCH("/api/v1/me/public-profile", { body });
      if (!data) throw error;
      return data;
    },
    onSuccess: (data) => client.setQueryData(["me", "public-profile"], data),
  });
  const p = profile.data;
  const changed =
    !!p &&
    (draft.full_name_en !== (p.full_name_en ?? "") ||
      draft.academic_title_ar !== (p.academic_title_ar ?? "") ||
      draft.academic_title_en !== (p.academic_title_en ?? "") ||
      draft.research_interests !== (p.research_interests ?? ""));
  useUnsavedChanges(changed);
  if (!p) return null;
  const consentLabel = teaches ? "أظهر اسمي ولقبي في صفحة قسمي" : "أظهر اسمي ولقبي على موقع الكلية";
  return (
    <>
      <SectionLabel>
        {teaches ? "الظهور في صفحة القسم على موقع الكلية" : "الظهور في «الكوادر» على موقع الكلية"}
      </SectionLabel>
      <Card className="overflow-hidden">
        <div className="flex items-center justify-between gap-3 px-4 py-3">
          <div>
            <p className="text-sm font-semibold text-text">{consentLabel}</p>
            <p className="mt-0.5 text-xs text-text-muted">
              {teaches
                ? "باختيارك وحدك، وتستطيع إيقافه متى شئت. لا يظهر بريدك ولا هاتفك."
                : "يظهر إن وضعك فريق الموقع في «الكوادر»، وباختيارك وحدك؛ توقفه متى شئت. لا يظهر بريدك ولا هاتفك."}
            </p>
          </div>
          <Switch
            checked={p.public_profile ?? false}
            label={consentLabel}
            disabled={save.isPending}
            onChange={(value) => save.mutate({ public_profile: value })}
          />
        </div>
        {/* The photo is a separate consent (owner, 2026-10-30): some show their name, not
            their face. */}
        <div className="flex items-center justify-between gap-3 border-t border-border-soft px-4 py-3">
          <div>
            <p className="text-sm font-semibold text-text">أظهر صورتي في صفحة الكوادر</p>
            <p className="mt-0.5 text-xs text-text-muted">
              صورتك الشخصية من «الحساب» أعلاه، ولا تظهر إلا مع اسمك.
            </p>
          </div>
          <Switch
            checked={p.public_photo ?? false}
            label="أظهر صورتي في صفحة الكوادر"
            disabled={save.isPending}
            onChange={(value) => save.mutate({ public_photo: value })}
          />
        </div>
        <div className="border-t border-border-soft sm:grid sm:grid-cols-2">
          <Field
            label="اللقب العلمي (مثل: أستاذ مشارك)"
            value={draft.academic_title_ar}
            maxLength={100}
            onChange={(e) => setDraft({ ...draft, academic_title_ar: e.target.value })}
          />
          <Field
            label="اللقب بالإنجليزية"
            dir="ltr"
            value={draft.academic_title_en}
            maxLength={100}
            onChange={(e) => setDraft({ ...draft, academic_title_en: e.target.value })}
          />
          <Field
            label="الاسم بالإنجليزية (للصفحة الإنجليزية)"
            dir="ltr"
            value={draft.full_name_en}
            maxLength={200}
            onChange={(e) => setDraft({ ...draft, full_name_en: e.target.value })}
          />
          <Field
            label="الاهتمامات البحثية (سطر واحد، اختياري)"
            value={draft.research_interests}
            maxLength={300}
            onChange={(e) => setDraft({ ...draft, research_interests: e.target.value })}
          />
          <div className="flex items-center justify-end px-4 py-2.5">
            <Button disabled={!changed || save.isPending} onClick={() => save.mutate(draft)}>
              {save.isPending ? "جارٍ الحفظ…" : "حفظ"}
            </Button>
          </div>
        </div>
        {save.isError && (
          <div className="px-4 pb-3">
            <Notice>{problemMessage(save.error)}</Notice>
          </div>
        )}
      </Card>
      <Qualifications />
      <Links />
    </>
  );
}

const DEGREES: { key: Schemas["QualificationDegreeEnum"]; label: string }[] = [
  { key: "phd", label: "دكتوراه" },
  { key: "master", label: "ماجستير" },
  { key: "higher_diploma", label: "دبلوم عالٍ" },
  { key: "bachelor", label: "بكالوريوس" },
  { key: "diploma", label: "دبلوم" },
  { key: "other", label: "أخرى" },
];
const degreeLabel = (key: string) => DEGREES.find((d) => d.key === key)?.label ?? key;

/** The member's degrees for the site's «الكوادر» (owner, 2026-10-30), highest first. */
function Qualifications() {
  const client = useQueryClient();
  const list = useQuery({
    queryKey: ["me", "qualifications"],
    queryFn: async () => ok(await api.GET("/api/v1/me/qualifications")) ?? [],
  });
  const empty = {
    degree: "master" as Schemas["QualificationDegreeEnum"],
    field: "",
    institution: "",
    year: "",
  };
  const [form, setForm] = useState(empty);
  // The degree being edited (owner, 2026-10-31: «لا يمكن تعديل المؤهلات بعد إضافتها»); null adds.
  const [editing, setEditing] = useState<number | null>(null);
  useUnsavedChanges(!!(form.field || form.institution || form.year));
  const refresh = () => client.invalidateQueries({ queryKey: ["me", "qualifications"] });
  const add = useMutation({
    mutationFn: async () => {
      const body = {
        degree: form.degree,
        field: form.field.trim(),
        institution: form.institution.trim(),
        year: form.year ? Number(form.year) : null,
      } as never;
      const { data, error } =
        editing === null
          ? await api.POST("/api/v1/me/qualifications", { body })
          : await api.PATCH("/api/v1/me/qualifications/{id}", {
              params: { path: { id: editing } },
              body,
            });
      if (!data) throw error;
    },
    onSuccess: () => {
      setForm(empty);
      setEditing(null);
      void refresh();
    },
  });
  const remove = useMutation({
    mutationFn: async (id: number) => {
      const { error, response } = await api.DELETE("/api/v1/me/qualifications/{id}", {
        params: { path: { id } },
      });
      if (!response.ok) throw error;
    },
    onSuccess: () => void refresh(),
  });
  const rows = list.data ?? [];
  return (
    <>
      <SectionLabel>مؤهلاتي العلمية</SectionLabel>
      <Card className="divide-y divide-border-soft">
        {rows.map((q) => (
          <div key={q.id} className="flex items-center gap-3 px-4 py-3 text-sm">
            <span className="min-w-0 flex-1">
              <b className="block text-text">
                {degreeLabel(q.degree)} في {q.field}
              </b>
              <span className="text-xs text-text-muted">
                {q.institution}
                {q.year ? ` · ${q.year}` : ""}
                {q.hidden ? " · أخفته الشؤون العلمية من الموقع" : ""}
              </span>
            </span>
            <button
              type="button"
              onClick={() => {
                setEditing(q.id);
                setForm({
                  degree: q.degree,
                  field: q.field,
                  institution: q.institution,
                  year: q.year ? String(q.year) : "",
                });
              }}
              aria-pressed={editing === q.id}
              className="min-h-11 shrink-0 px-2 text-sm text-primary hover:underline aria-pressed:font-semibold"
            >
              تعديل
            </button>
            <button
              type="button"
              onClick={() => remove.mutate(q.id)}
              className="min-h-11 shrink-0 px-2 text-sm text-text-muted hover:text-danger-strong"
            >
              حذف
            </button>
          </div>
        ))}
        {!rows.length && (
          <p className="px-4 py-3 text-sm text-text-muted">
            لم تُضف مؤهلات بعد. تظهر في صفحة الكوادر حين تفعّل ظهورك أعلاه.
          </p>
        )}
        <form
          className="grid gap-2 px-4 py-3 sm:grid-cols-[auto_1fr_1fr_6rem_auto] sm:items-end"
          onSubmit={(e) => {
            e.preventDefault();
            if (form.field.trim() && form.institution.trim()) add.mutate();
          }}
        >
          <label className="text-xs text-text-muted">
            الدرجة
            <Select
              value={form.degree}
              onChange={(e) =>
                setForm({ ...form, degree: e.target.value as Schemas["QualificationDegreeEnum"] })
              }
              className="mt-1 block min-h-11 w-full rounded-md border border-border bg-surface px-2 text-sm text-text"
            >
              {DEGREES.map((d) => (
                <option key={d.key} value={d.key}>
                  {d.label}
                </option>
              ))}
            </Select>
          </label>
          <label className="text-xs text-text-muted">
            التخصص
            <input
              value={form.field}
              maxLength={150}
              onChange={(e) => setForm({ ...form, field: e.target.value })}
              className="mt-1 block min-h-11 w-full rounded-md border border-border bg-surface px-3 text-sm text-text"
            />
          </label>
          <label className="text-xs text-text-muted">
            الجامعة
            <input
              value={form.institution}
              maxLength={150}
              onChange={(e) => setForm({ ...form, institution: e.target.value })}
              className="mt-1 block min-h-11 w-full rounded-md border border-border bg-surface px-3 text-sm text-text"
            />
          </label>
          <label className="text-xs text-text-muted">
            السنة
            <input
              inputMode="numeric"
              dir="ltr"
              value={form.year}
              maxLength={4}
              onChange={(e) => setForm({ ...form, year: e.target.value.replace(/\D/g, "") })}
              className="mt-1 block min-h-11 w-full rounded-md border border-border bg-surface px-3 text-sm text-text"
            />
          </label>
          <Button
            type="submit"
            disabled={add.isPending}
            why={form.field.trim() && form.institution.trim() ? undefined : "أكمل التخصص والجامعة"}
          >
            {editing === null ? "إضافة" : "حفظ التعديل"}
          </Button>
          {editing !== null && (
            <button
              type="button"
              onClick={() => {
                setEditing(null);
                setForm(empty);
              }}
              className="min-h-11 px-2 text-sm text-text-muted hover:text-text sm:col-span-full sm:justify-self-end"
            >
              إلغاء التعديل
            </button>
          )}
        </form>
        {(add.isError || remove.isError) && (
          <div className="px-4 py-3">
            <Notice>{problemMessage(add.error ?? remove.error)}</Notice>
          </div>
        )}
      </Card>
    </>
  );
}

/** The member's accounts elsewhere (owner, 2026-10-31): name + link; each appears on their
 *  site page only when its switch is on. */
function Links() {
  const client = useQueryClient();
  const list = useQuery({
    queryKey: ["me", "links"],
    queryFn: async () => ok(await api.GET("/api/v1/me/links")) ?? [],
  });
  const empty = { label: "", url: "" };
  const [form, setForm] = useState(empty);
  useUnsavedChanges(!!(form.label || form.url));
  const refresh = () => client.invalidateQueries({ queryKey: ["me", "links"] });
  const add = useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/v1/me/links", {
        body: { label: form.label.trim(), url: form.url.trim(), public: true } as never,
      });
      if (!data) throw error;
    },
    onSuccess: () => {
      setForm(empty);
      void refresh();
    },
  });
  const toggle = useMutation({
    mutationFn: async ({ id, shown }: { id: number; shown: boolean }) => {
      const { data, error } = await api.PATCH("/api/v1/me/links/{id}", {
        params: { path: { id } },
        body: { public: shown } as never,
      });
      if (!data) throw error;
    },
    onSuccess: () => void refresh(),
  });
  const remove = useMutation({
    mutationFn: async (id: number) => {
      const { error, response } = await api.DELETE("/api/v1/me/links/{id}", {
        params: { path: { id } },
      });
      if (!response.ok) throw error;
    },
    onSuccess: () => void refresh(),
  });
  const rows = list.data ?? [];
  const failed = add.error ?? toggle.error ?? remove.error;
  return (
    <>
      <SectionLabel>حساباتي على الشبكات</SectionLabel>
      <Card className="divide-y divide-border-soft">
        {rows.map((link) => (
          <div key={link.id} className="flex items-center gap-3 px-4 py-3 text-sm">
            <span className="min-w-0 flex-1">
              <b className="block text-text">{link.label}</b>
              <a
                href={link.url}
                target="_blank"
                rel="noopener noreferrer"
                dir="ltr"
                className="block truncate text-xs text-primary hover:underline"
              >
                {link.url}
              </a>
              <span className="text-xs text-text-muted">
                {link.public ? "يظهر في صفحتك على الموقع" : "لا يظهر في الموقع"}
              </span>
            </span>
            <Switch
              checked={!!link.public}
              label={`إظهار ${link.label} في الموقع`}
              disabled={toggle.isPending}
              onChange={(shown) => toggle.mutate({ id: link.id, shown })}
            />
            <button
              type="button"
              onClick={() => remove.mutate(link.id)}
              className="min-h-11 shrink-0 px-2 text-sm text-text-muted hover:text-danger-strong"
            >
              حذف
            </button>
          </div>
        ))}
        {!rows.length && (
          <p className="px-4 py-3 text-sm text-text-muted">
            أضف حساباتك (LinkedIn، Google Scholar، ResearchGate…) واختر ما يظهر منها في صفحتك على
            الموقع.
          </p>
        )}
        <form
          className="grid gap-2 px-4 py-3 sm:grid-cols-[12rem_1fr_auto] sm:items-end"
          onSubmit={(e) => {
            e.preventDefault();
            if (form.label.trim() && form.url.trim()) add.mutate();
          }}
        >
          <label className="text-xs text-text-muted">
            الاسم
            <input
              value={form.label}
              maxLength={60}
              placeholder="LinkedIn"
              onChange={(e) => setForm({ ...form, label: e.target.value })}
              className="mt-1 block min-h-11 w-full rounded-md border border-border bg-surface px-3 text-sm text-text"
            />
          </label>
          <label className="text-xs text-text-muted">
            الرابط
            <input
              value={form.url}
              maxLength={300}
              dir="ltr"
              inputMode="url"
              placeholder="https://"
              onChange={(e) => setForm({ ...form, url: e.target.value })}
              className="mt-1 block min-h-11 w-full rounded-md border border-border bg-surface px-3 text-sm text-text"
            />
          </label>
          <Button
            type="submit"
            disabled={add.isPending}
            why={form.label.trim() && form.url.trim() ? undefined : "أكمل الاسم والرابط"}
          >
            إضافة
          </Button>
        </form>
        {failed && (
          <div className="px-4 py-3">
            <Notice>{problemMessage(failed)}</Notice>
          </div>
        )}
      </Card>
    </>
  );
}

function PushCard() {
  const [state, setState] = useState<PushState | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  useEffect(() => {
    void pushState()
      .then(setState)
      .catch(() => setState("unsupported"));
  }, []);
  if (state === null) return null;

  async function flip() {
    setBusy(true);
    setProblem("");
    try {
      setState(state === "on" ? await disablePush() : await enablePush());
    } catch {
      // Silent failures left users thinking push was on (owner, 2026-10-01).
      setProblem("تعذّر تغيير الإشعارات على هذا الجهاز الآن. أعد المحاولة.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className="flex flex-wrap items-center gap-3 p-4">
      <BellRing size={22} className="shrink-0 text-primary" aria-hidden />
      <div className="min-w-0 flex-1">
        <p className="text-sm font-semibold text-text">الإشعارات على هذا الجهاز</p>
        <p className="text-sm leading-relaxed text-text-muted">{PUSH_TEXT[state]}</p>
        {problem && (
          <p className="mt-1 text-xs text-danger-strong" role="alert">
            {problem}
          </p>
        )}
      </div>
      {state === "needs-install" ? (
        <Link to="/install">
          <Button variant="secondary">طريقة التثبيت</Button>
        </Link>
      ) : state === "on" || state === "off" ? (
        <Button variant={state === "on" ? "secondary" : "primary"} onClick={flip} disabled={busy}>
          {state === "on" ? "إيقاف" : "تفعيل"}
        </Button>
      ) : null}
      {busy && (
        <span className="sr-only" role="status">
          لحظة…
        </span>
      )}
    </Card>
  );
}

const PHOTO_MAX_MB = 3;

/**
 * The profile photo, for everyone (owner, 2026-10-30): up to 3 MB, JPG/PNG/WEBP; the server
 * keeps a 512 px square. It replaces the initials wherever the person appears. The upload
 * shows its progress and result.
 */
function PhotoRow() {
  const me = useMe();
  const client = useQueryClient();
  const [upload, setUpload] = useState<UploadItem | null>(null);
  const photoId = me.data?.photo ?? null;
  const choose = async (file: File) => {
    if (file.size > PHOTO_MAX_MB * 1024 * 1024) {
      setUpload({
        state: "error",
        name: file.name,
        message: `حجم الصورة أكبر من ${PHOTO_MAX_MB} ميغابايت — اختر صورة أصغر.`,
      });
      return;
    }
    setUpload({ state: "uploading", name: file.name, progress: null });
    try {
      const stored = await postWithProgress<{ public_id: string }>(
        "/api/v1/files",
        formData({ file, purpose: "photo" }),
        (progress) => setUpload({ state: "uploading", name: file.name, progress }),
      );
      const { error, response } = await api.PATCH("/api/v1/me", {
        body: { photo: stored.public_id },
      });
      if (!response.ok) throw error;
      setUpload({ state: "done", name: file.name, message: "حُدّثت صورتك" });
      await client.invalidateQueries({ queryKey: ["me"] });
    } catch (error) {
      setUpload({ state: "error", name: file.name, message: problemMessage(error) });
    }
  };
  const remove = async () => {
    await api.PATCH("/api/v1/me", { body: { photo: null } });
    setUpload(null);
    await client.invalidateQueries({ queryKey: ["me"] });
  };
  return (
    <div className="space-y-3 px-4 py-3">
      <div className="flex items-center gap-3">
        <Avatar
          text={initials(me.data?.full_name_ar ?? "")}
          size="2xl"
          tone="primary"
          photo={photoId}
        />
        <span className="min-w-0 flex-1">
          <b className="block text-sm text-text">{me.data?.full_name_ar}</b>
          <span className="flex flex-wrap items-center gap-x-4">
            <label className="inline-flex min-h-11 cursor-pointer items-center text-sm font-semibold text-primary">
              {photoId ? "تغيير الصورة" : "إضافة صورة"}
              <input
                type="file"
                accept=".jpg,.jpeg,.png,.webp"
                className="sr-only"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  e.target.value = "";
                  if (file) void choose(file);
                }}
              />
            </label>
            {photoId && (
              <button
                type="button"
                onClick={() => void remove()}
                className="min-h-11 text-sm text-text-muted hover:text-text"
              >
                إزالة الصورة
              </button>
            )}
          </span>
          <span className="block text-xs text-text-muted">
            JPG أو PNG أو WEBP، حتى {PHOTO_MAX_MB} ميغابايت
          </span>
        </span>
      </div>
      {upload && (
        <UploadStatus
          upload={upload}
          onDismiss={upload.state !== "uploading" ? () => setUpload(null) : undefined}
        />
      )}
    </div>
  );
}

/**
 * Staff correct their own name (owner, 2026-11-08). A student's name belongs to the student
 * record and the registrar corrects it, so students never see this row.
 */
function MyName() {
  const me = useMe();
  const client = useQueryClient();
  const toast = useToast();
  const [draft, setDraft] = useState<{ ar: string; en: string } | null>(null);
  const save = useMutation({
    mutationFn: async (body: { full_name_ar: string; full_name_en: string }) => {
      const { data, error } = await api.PATCH("/api/v1/me/name", { body });
      if (!data) throw error;
      return data;
    },
    onSuccess: (data) => {
      client.setQueryData(["me"], data);
      void client.invalidateQueries({ queryKey: ["me"] });
      setDraft(null);
      toast("حُفظ اسمك");
    },
  });
  const nameAr = me.data?.full_name_ar ?? "";
  const nameEn = me.data?.full_name_en ?? "";
  const changed = !!draft && (draft.ar.trim() !== nameAr || draft.en.trim() !== nameEn);
  useUnsavedChanges(changed);
  if (!me.data) return null;
  if (!draft) {
    return (
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-3">
        <span className="min-w-0 flex-1">
          <span className="block text-xs text-text-muted">الاسم</span>
          <span className="block text-sm text-text">{nameAr}</span>
          {nameEn && (
            <span className="block text-xs text-text-muted" dir="ltr">
              {nameEn}
            </span>
          )}
        </span>
        <button
          type="button"
          onClick={() => setDraft({ ar: nameAr, en: nameEn })}
          className="min-h-11 text-sm font-semibold text-primary hover:underline"
        >
          تعديل الاسم
        </button>
      </div>
    );
  }
  return (
    <form
      className="space-y-3 py-3"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate({ full_name_ar: draft.ar, full_name_en: draft.en });
      }}
    >
      <div className="overflow-hidden rounded-md border border-border-soft mx-4">
        <Field
          label="الاسم بالعربية"
          value={draft.ar}
          onChange={(e) => setDraft({ ...draft, ar: e.target.value })}
          required
          autoFocus
          autoComplete="name"
        />
        <Field
          label="الاسم بالإنجليزية (اختياري)"
          dir="ltr"
          className="text-end"
          value={draft.en}
          onChange={(e) => setDraft({ ...draft, en: e.target.value })}
        />
      </div>
      <p className="px-4 text-xs text-text-muted">
        يظهر اسمك هكذا في البوابة، وفي صفحة قسمك على موقع الكلية إن اخترت الظهور فيها.
      </p>
      {save.isError && (
        <div className="px-4">
          <Notice>{problemMessage(save.error)}</Notice>
        </div>
      )}
      <div className="flex flex-wrap gap-2 px-4">
        <Button
          type="submit"
          className="px-5"
          disabled={!draft.ar.trim() || !changed || save.isPending}
          why={!draft.ar.trim() ? "اكتب اسمك بالعربية" : !changed ? "لم يتغير شيء" : undefined}
        >
          {save.isPending ? "لحظة…" : "حفظ الاسم"}
        </Button>
        <Button
          type="button"
          variant="secondary"
          className="px-5"
          onClick={() => {
            setDraft(null);
            save.reset();
          }}
        >
          إلغاء
        </Button>
      </div>
    </form>
  );
}

/** A student's email (confirmed by a code sent to the new address), phone and photo
 *  (docs/03 §3.10; review 2026-10-25 decisions, item 13). */
function MyDetails() {
  const me = useMe();
  const client = useQueryClient();
  const refresh = () => client.invalidateQueries({ queryKey: ["me"] });
  const [phone, setPhone] = useState<string | null>(null);
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [sentTo, setSentTo] = useState<string | null>(null);
  const saveContact = useMutation({
    mutationFn: async (body: { phone_e164?: string; photo?: string | null }) => {
      const { data, error } = await api.PATCH("/api/v1/me", { body });
      if (!data) throw error;
      return data;
    },
    onSuccess: () => {
      setPhone(null);
      void refresh();
    },
  });
  const sendCode = useMutation({
    mutationFn: async () => {
      const { error, response } = await api.POST("/api/v1/me/email", { body: { email } });
      if (!response.ok) throw error;
    },
    onSuccess: () => setSentTo(email.trim().toLowerCase()),
  });
  const confirm = useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/v1/me/email/confirm", {
        body: { email: sentTo!, code },
      });
      if (!data) throw error;
    },
    onSuccess: () => {
      setSentTo(null);
      setEmail("");
      setCode("");
      void refresh();
    },
  });
  const failed = saveContact.error ?? sendCode.error ?? confirm.error;
  const [changing, setChanging] = useState(false);
  const student = me.data?.student ?? null;
  const currentPhone = me.data?.phone_e164 ?? "";
  useUnsavedChanges((phone !== null && phone !== currentPhone) || !!email.trim());
  return (
    <Card className="divide-y divide-border-soft">
      <PhotoRow />
      <div className="px-4 py-3">
        <p className="text-xs text-text-muted">البريد</p>
        <p className="text-sm text-text" dir="ltr">
          {me.data?.email}
        </p>
        {sentTo ? (
          <div className="mt-2 space-y-2">
            <OtpInput label={`الرمز المرسل إلى ${sentTo}`} value={code} onChange={setCode} />
            <div className="flex flex-wrap gap-2">
              <Button
                onClick={() => confirm.mutate()}
                disabled={confirm.isPending}
                why={code.length === 6 ? undefined : "أدخل الرمز المكوّن من 6 أرقام"}
              >
                تأكيد البريد الجديد
              </Button>
              <Button variant="secondary" onClick={() => setSentTo(null)}>
                تراجع
              </Button>
            </div>
          </div>
        ) : (
          <form
            className="mt-2 flex flex-wrap gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              if (email.trim()) sendCode.mutate();
            }}
          >
            <input
              type="email"
              dir="ltr"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="البريد الجديد"
              aria-label="البريد الجديد"
              className="min-h-11 flex-1 rounded-md border border-border bg-surface px-3 text-sm"
            />
            <Button type="submit" variant="secondary" disabled={sendCode.isPending}>
              أرسل رمزًا
            </Button>
          </form>
        )}
      </div>
      <form
        className="px-4 py-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (phone !== null) saveContact.mutate({ phone_e164: phone });
        }}
      >
        <label className="text-xs text-text-muted" htmlFor="my-phone">
          الهاتف
        </label>
        <div className="mt-1 flex flex-wrap gap-2">
          <input
            id="my-phone"
            type="tel"
            dir="ltr"
            value={phone ?? currentPhone}
            onChange={(e) => setPhone(e.target.value)}
            placeholder="0912345678"
            className="min-h-11 flex-1 rounded-md border border-border bg-surface px-3 text-sm"
          />
          <Button type="submit" variant="secondary" disabled={saveContact.isPending}>
            حفظ
          </Button>
        </div>
      </form>
      {student && (
        <div className="flex min-h-14 flex-wrap items-center justify-between gap-2 px-4 py-3">
          <span className="min-w-0">
            <span className="block text-xs text-text-muted">الفصل الدراسي</span>
            <span className="block text-sm text-text">
              {placeOf(planSemester(student.level, student.semester))}
            </span>
            {!student.semester_changeable && (
              <span className="block text-xs text-text-muted">لتعديله راجع قسمك.</span>
            )}
          </span>
          {student.semester_changeable && (
            <Button variant="secondary" onClick={() => setChanging(true)}>
              تبديل الفصل
            </Button>
          )}
        </div>
      )}
      {failed && (
        <div className="px-4 py-3">
          <Notice>{problemMessage(failed)}</Notice>
        </div>
      )}
      {student && changing && (
        <SemesterDialog student={student} mode="change" onClose={() => setChanging(false)} />
      )}
    </Card>
  );
}
