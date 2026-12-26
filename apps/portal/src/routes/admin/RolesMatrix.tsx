import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";

import { PortalShell } from "../../components/PortalShell";
import { Card, Notice, ScrollRegion, WithSide } from "../../components/ui";
import { api, ok } from "../../lib/api";
import { downloadCsv, num } from "../../lib/reports";
import { Select } from "../../components/Select";

/** What each capability lets a role do (accounts/rbac.py; docs/03 is the reference). */
const CAPABILITY: Record<string, string> = {
  "settings.manage": "إعدادات النظام",
  "structure.manage": "تعديل الهيكل الأكاديمي",
  "structure.view": "عرض الهيكل الأكاديمي",
  "users.view": "عرض المستخدمين",
  "users.reset_password": "إعادة تعيين كلمة المرور",
  "users.rename": "تعديل اسم المستخدم",
  "users.delete": "حذف حساب أُنشئ خطأً",
  "audit.view": "سجل التدقيق",
  "audit.domain": "سجل عمليات مجال العمل",
  "courses.view": "عرض المواد",
  "courses.manage": "المواد والتعيينات",
  "courses.delete": "حذف المواد",
  "programs.delete": "حذف برنامج",
  "courses.unassign": "إزالة تعيينات المواد",
  "membership.manage": "إضافة أعضاء القسم",
  "membership.remove": "إزالة أعضاء القسم",
  "learning.view": "عرض المحاضرات والأعمال",
  "learning.manage": "المحاضرات والواجبات والاختبارات والامتحانات",
  "learning.delete": "حذف المحاضرات والواجبات والاختبارات والامتحانات",
  "students.view": "عرض سجلات الطلاب",
  "students.import": "استيراد سجل الطلاب",
  "students.manage": "إضافة سجلات الطلاب وتعديلها",
  "students.delete": "حذف سجل طالب أُضيف خطأً",
  "students.status": "تغيير حالة الطالب",
  "students.promote": "ترقية الطلاب إلى الفصل التالي",
  "students.finish": "تسجيل «متخرج» أو «منسحب»",
  "registration.approve": "اعتماد طلبات التسجيل",
  "enrollment.manage": "التسجيل في المواد",
  "results.manage": "رفع النتائج ونشرها",
  "results.view": "عرض النتائج",
  "results.correct": "طلب تعديل نتيجة",
  "results.approve": "الموافقة على تعديل النتائج",
  "results.settings": "إعدادات عرض النتائج",
  "results.settings_view": "الاطلاع على إعدادات النتائج",
  "results.delete": "حذف دفعة نتائج",
  "regulations.manage": "نشر اللوائح",
  "cases.manage": "إدارة حالات الطلاب",
  "cases.view": "عرض الحالات",
  "admissions.manage": "إدارة القبول: الدورات والقوالب والقرار",
  "admissions.review": "مراجعة طلبات التقديم",
  "admissions.view": "عرض طلبات التقديم",
  "reports.department": "تقارير القسم",
  "reports.teachers": "مؤشرات الأساتذة",
  "reports.admissions": "تقارير القبول",
  "reports.affairs": "تقارير شؤون الطلاب",
  "hr.view": "الموارد البشرية",
  "hr.notify": "تنبيه الأساتذة",
  "content.manage": "محتوى الموقع",
  "news.manage": "الأخبار",
  "events.manage": "الفعاليات",
  // Rows the owner added to the matrix after the review of 2026-11-10.
  "users.create": "إنشاء حساب موظف",
  "roles.grant": "منح الأدوار وسحبها",
  "deletions.approve": "الموافقة على طلبات الحذف",
  "deletions.approve_records": "الموافقة على حذف الطلاب والمواد والبرامج",
  "records.delete_all": "حذف سجل مع كل ما يتبعه",
  "backups.download": "تنزيل نسخة احتياطية",
  "backups.restore": "استعادة نسخة احتياطية",
  "staff_profiles.moderate": "حجب صورة أو مؤهل من «الكوادر»",
  "site_staff.manage": "كوادر الموقع: الإضافة والتصنيف",
};
const GROUPS: [string, string[]][] = [
  [
    "النظام",
    [
      "settings",
      "structure",
      "programs",
      "users",
      "roles",
      "deletions",
      "records",
      "backups",
      "audit",
    ],
  ],
  ["القسم والتدريس", ["courses", "membership", "learning"]],
  ["الطلاب والتسجيل", ["students", "registration", "enrollment"]],
  ["النتائج", ["results"]],
  ["شؤون الطلاب", ["regulations", "cases"]],
  ["القبول", ["admissions"]],
  ["التقارير والموارد البشرية", ["reports", "hr"]],
  ["الموقع", ["content", "news", "events", "site_staff", "staff_profiles"]],
];

type Scoped = { department_scoped: boolean; program_scoped: boolean };
/** Where a role holds what it holds: its programme, its department, or everywhere. */
const scopeMark = (r: Scoped) =>
  r.program_scoped ? "برنامجه" : r.department_scoped ? "قسمه" : "✓";
const scopeName = (r: Scoped) =>
  r.program_scoped ? "برنامج واحد (إلزامي)" : r.department_scoped ? "قسم واحد (إلزامي)" : "الكلية";

/**
 * «الأدوار والصلاحيات» (review 2026-09-29 PR 7, board DesktopRolesMatrix): read-only — the
 * matrix is what the code enforces, so changing it is a code change reviewed against docs/03.
 * Roles are given to people from «المستخدمون».
 */
export function Roles() {
  const matrix = useQuery({
    queryKey: ["roles"],
    queryFn: async () => ok(await api.GET("/api/v1/roles")) ?? null,
  });
  const [picked, setPicked] = useState("system_admin");
  const m = matrix.data;
  const roles = m?.roles ?? [];
  const role = roles.find((r) => r.key === picked) ?? roles[0];
  const caps = m?.capabilities ?? [];
  const mine = caps.filter((c) => role && c.roles.includes(role.key));
  const grouped = GROUPS.map(([title, prefixes]) => ({
    title,
    rows: caps.filter((c) => prefixes.includes(c.key.split(".")[0]!)),
  })).filter((g) => g.rows.length);
  const csv = () =>
    downloadCsv(
      "roles-matrix",
      ["الصلاحية", ...roles.map((r) => r.label)],
      caps.map((c) => [
        CAPABILITY[c.key] ?? c.key,
        ...roles.map((r) => (c.roles.includes(r.key) ? scopeMark(r) : "")),
      ]),
    );
  return (
    <PortalShell
      title={`الأدوار والصلاحيات · ${num(roles.length)}`}
      subtitle="للقراءة: المصفوفة كما يطبّقها النظام (docs/03). تُمنح الأدوار للأشخاص من «المستخدمون»."
      back={{ label: "إدارة النظام", to: "/system" }}
      titleAction={
        <button
          type="button"
          onClick={csv}
          aria-label="تصدير المصفوفة"
          className="min-h-11 whitespace-nowrap rounded-md border border-border px-3 text-sm font-semibold hover:bg-surface-alt lg:min-h-9"
        >
          <span className="lg:hidden">CSV</span>
          <span className="hidden lg:inline">تصدير المصفوفة</span>
        </button>
      }
    >
      <WithSide
        side={
          role && (
            <Card className="p-4 text-sm">
              <b className="block text-base text-text">{role.label}</b>
              <dl className="mt-2 divide-y divide-border-soft">
                {[
                  [
                    "المعرّف",
                    <bdi key="k" className="font-mono text-xs">
                      {role.key}
                    </bdi>,
                  ],
                  ["النطاق", scopeName(role)],
                  ["المستخدمون", num(role.users)],
                  ["الصلاحيات", num(mine.length)],
                ].map(([k, v]) => (
                  <div key={String(k)} className="flex justify-between gap-3 py-1.5">
                    <dt className="text-text-muted">{k}</dt>
                    <dd className="font-semibold text-text">{v}</dd>
                  </div>
                ))}
              </dl>
              <ul className="mt-3 space-y-1 text-xs text-text-muted">
                {mine.map((c) => (
                  <li key={c.key}>· {CAPABILITY[c.key] ?? c.key}</li>
                ))}
              </ul>
              <Link
                to={`/system/users?role=${role.key}`}
                className="tap-44 mt-4 inline-block font-semibold text-primary hover:underline"
              >
                من يحمل هذا الدور
              </Link>
            </Card>
          )
        }
      >
        {matrix.isError && <Notice>تعذّر تحميل المصفوفة.</Notice>}
        {/* Phones: no sideways matrix — pick a role (a select: 14 chips ran off the screen),
            its card and permissions follow. */}
        <label className="block lg:hidden">
          <span className="block px-1 text-xs text-text-muted">الدور</span>
          <Select
            value={role?.key ?? ""}
            onChange={(e) => setPicked(e.target.value)}
            className="mt-1 block min-h-11 w-full rounded-md border border-border bg-surface px-3 text-sm font-semibold"
          >
            {roles.map((r) => (
              <option key={r.key} value={r.key}>
                {r.label} · {num(r.users)}
              </option>
            ))}
          </Select>
        </label>
        <Card framed className="hidden overflow-hidden lg:block">
          <ScrollRegion label="مصفوفة الصلاحيات">
            <table className="w-full min-w-[720px] text-xs">
              <thead className="bg-surface-alt text-text-muted">
                <tr>
                  <th scope="col" className="min-w-48 px-3 py-2 text-start font-medium">
                    الصلاحية
                  </th>
                  {roles.map((r) => (
                    <th key={r.key} scope="col" className="px-1 py-2 align-bottom font-medium">
                      {/* Horizontal, wrapped on two lines: vertical Arabic read bottom-up (owner,
                          2026-10-30: «fix the direction»). */}
                      <button
                        type="button"
                        onClick={() => setPicked(r.key)}
                        aria-pressed={role?.key === r.key}
                        className={`mx-auto block w-16 rounded-md px-1 py-1 text-center text-[11px] leading-snug hover:text-text ${role?.key === r.key ? "bg-primary-soft font-bold text-primary-700" : ""}`}
                      >
                        {r.label}
                      </button>
                    </th>
                  ))}
                </tr>
              </thead>
              {grouped.map((g) => (
                <tbody key={g.title} className="divide-y divide-border-soft">
                  <tr className="bg-bg-subtle">
                    <th
                      scope="rowgroup"
                      colSpan={roles.length + 1}
                      className="px-3 py-1.5 text-start text-[11px] font-semibold text-text-muted"
                    >
                      {g.title}
                    </th>
                  </tr>
                  {g.rows.map((c) => (
                    <tr key={c.key}>
                      <th
                        scope="row"
                        className="min-w-48 px-3 py-2 text-start font-normal text-text"
                      >
                        {CAPABILITY[c.key] ?? c.key}
                      </th>
                      {roles.map((r) => {
                        const has = c.roles.includes(r.key);
                        return (
                          <td
                            key={r.key}
                            className={`px-1 py-2 text-center ${role?.key === r.key ? "bg-primary-soft/30" : ""}`}
                          >
                            {has ? (
                              <span
                                className={`inline-grid min-w-6 place-items-center rounded-sm px-1 py-0.5 font-bold ${scopeMark(r) !== "✓" ? "bg-info-soft text-info-strong" : "bg-success-soft text-success-strong"}`}
                              >
                                {scopeMark(r)}
                              </span>
                            ) : (
                              <span className="text-control-off" aria-label="لا">
                                —
                              </span>
                            )}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              ))}
            </table>
          </ScrollRegion>
        </Card>
        <p className="mt-2 hidden text-xs text-text-muted lg:block">
          ✓ في كل الكلية · «قسمه» داخل قسمه فقط · «برنامجه» داخل برنامجه فقط · — لا يملكها. اختر
          عمود دور لترى تفاصيله.
        </p>
      </WithSide>
    </PortalShell>
  );
}
