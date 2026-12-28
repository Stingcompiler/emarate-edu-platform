import type { Schemas } from "@ecst/api";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";

import { CoursePick, courseStudents, useStaffedCourses } from "../../components/CoursePick";
import { PortalShell } from "../../components/PortalShell";
import {
  Button,
  Card,
  Field,
  Notice,
  SectionLabel,
  TextArea,
  problemMessage,
  WithSide,
} from "../../components/ui";
import { api, everyPage } from "../../lib/api";
import { useUnsavedChanges } from "../../lib/useUnsavedChanges";
import { hasRole, useMe } from "../../lib/auth";
import { can } from "../../lib/nav";
import { ALL } from "../../components/Pager";

type Option = {
  key: string;
  label: string;
  scope: "college" | "department" | "program" | "offering" | "track";
  scope_id: number | null;
  audience: "public" | "all_internal" | "students" | "staff";
};

/** The choice «طلاب مادة محددة», among the wider audiences. */
const COURSE = "course";

/** A TA announces to a course only when the teacher allowed it (docs/03 §3.9); a department
 *  manager/supervisor to every course of the department. */
const mayAnnounce = (c: Schemas["MyCourse"]) => c.my_role !== "ta" || !!c.ta_can_notify;

/** Boards: TeacherAnnouncement, SiteManagerAnnouncementNew (phone); desktop derived.
 *  The server re-checks every scope/audience (docs/03 §7 «إعلانات»). */
export function AnnouncementNew() {
  const unsaved = useUnsavedChanges();
  const me = useMe();
  const navigate = useNavigate();
  // Courses taught plus, for a department manager/supervisor, the department's courses.
  const courses = useStaffedCourses();
  const departments = useQuery({
    queryKey: ["departments"],
    queryFn: async () =>
      everyPage((page) => api.GET("/api/v1/departments", { params: { query: { ...ALL, page } } })),
    enabled: can(me.data, "learning.manage"),
  });
  const programs = useQuery({
    queryKey: ["programs", "all"],
    queryFn: async () =>
      everyPage((page) => api.GET("/api/v1/programs", { params: { query: { ...ALL, page } } })),
    enabled: can(me.data, "learning.manage"),
  });
  const options = useMemo<Option[]>(() => {
    const list: Option[] = [];
    if (can(me.data, "content.manage")) {
      list.push({
        key: "public",
        label: "الجميع — يظهر على الموقع العام",
        scope: "college",
        scope_id: null,
        audience: "public",
      });
      list.push({
        key: "internal",
        label: "كل مستخدمي البوابة",
        scope: "college",
        scope_id: null,
        audience: "all_internal",
      });
    }
    if (hasRole(me.data, "head_registrar", "system_admin", "system_supervisor"))
      list.push({
        key: "students",
        label: "كل طلاب الكلية",
        scope: "college",
        scope_id: null,
        audience: "students",
      });
    if (hasRole(me.data, "academic_affairs", "system_admin", "system_supervisor"))
      list.push({
        key: "staff",
        label: "كل الأساتذة والمعيدين",
        scope: "college",
        scope_id: null,
        audience: "staff",
      });
    const scope = me.data?.capabilities?.["learning.manage"];
    for (const d of departments.data ?? []) {
      if (scope?.everything || scope?.departments.includes(d.id))
        list.push({
          key: `d${d.id}`,
          label: `قسم ${d.name_ar} — الجميع`,
          scope: "department",
          scope_id: d.id,
          audience: "all_internal",
        });
    }
    // A programme's head or supervisor addresses the programme, never the whole department.
    for (const r of me.data?.roles ?? [])
      if (r.program && scope?.programs.includes(r.program))
        list.push({
          key: `g${r.program}`,
          label: `برنامج ${r.program_name} — الجميع`,
          scope: "program",
          scope_id: r.program,
          audience: "all_internal",
        });
    // One track of a programme that branches: its students (owner, 2026-12-23).
    for (const p of programs.data ?? [])
      if (
        scope?.everything ||
        scope?.departments.includes(p.department) ||
        scope?.programs.includes(p.id)
      )
        for (const t of p.tracks)
          list.push({
            key: `t${t.id}`,
            label: `طلاب ${p.name_ar} — تخصص ${t.name_ar}`,
            scope: "track",
            scope_id: t.id,
            audience: "students",
          });
    // A department's news on its page of the college site — its manager's alone (owner
    // decision 2026-09-30); the server checks the same rule.
    for (const r of me.data?.roles ?? [])
      if (r.role === "department_manager" && r.department)
        list.push({
          key: `p${r.department}`,
          label: `قسم ${r.department_name} — خبر على صفحة القسم في الموقع العام`,
          scope: "department",
          scope_id: r.department,
          audience: "public",
        });
    return list;
  }, [me.data, departments.data, programs.data]);
  // Nobody is chosen for the author, unless they came from a course's page (owner, 2026-12-25).
  const [params] = useSearchParams();
  const [picked, setPicked] = useState(params.get("offering") ? COURSE : "");
  const [offering, setOffering] = useState(Number(params.get("offering")) || undefined);
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const announced = (courses.data ?? []).filter(mayAnnounce);
  const course = announced.find((c) => c.offering_id === offering);
  // Someone who only teaches has nothing but courses to choose from.
  const onlyCourses = !options.length && !departments.isLoading && !programs.isLoading;
  const toCourse = picked === COURSE || onlyCourses;
  const option: Option | undefined = !toCourse
    ? options.find((o) => o.key === picked)
    : course && {
        key: COURSE,
        label: `طلاب ${course.code} — ${course.name_ar} · ${courseStudents(course)}`,
        scope: "offering",
        scope_id: course.offering_id,
        audience: "students",
      };
  const pickCourse = (
    <CoursePick
      value={offering}
      onChange={(next) => {
        setOffering(next);
        unsaved.changed();
      }}
      allow={mayAnnounce}
    />
  );
  const save = useMutation({
    mutationFn: async (publish: boolean) => {
      const html = body
        .split(/\n{2,}/)
        .map(
          (p) =>
            `<p>${p.replace(/[<>&]/g, (c) => ({ "<": "&lt;", ">": "&gt;", "&": "&amp;" })[c]!).replace(/\n/g, "<br>")}</p>`,
        )
        .join("");
      const { data, error } = await api.POST("/api/v1/announcements", {
        body: {
          scope: option!.scope,
          scope_id: option!.scope_id,
          audience: option!.audience,
          title,
          body: html,
        } as never,
      });
      if (!data) throw error;
      if (publish)
        await api.POST("/api/v1/announcements/{public_id}/publish", {
          params: { path: { public_id: data.public_id } },
        });
    },
    onSuccess: () => {
      unsaved.saved();
      navigate("/announcements");
    },
  });
  return (
    <PortalShell title="إعلان جديد" back={{ label: "الإعلانات", to: "/announcements" }}>
      <div className="contents" onInput={unsaved.onInput}>
        <WithSide
          side={
            // Desktop: how the announcement will read, as it is typed.
            <div>
              <SectionLabel>معاينة</SectionLabel>
              <Card className="p-4">
                <p className="text-xs text-text-muted">{option?.label ?? "اختر من يصله الإعلان"}</p>
                <h2 className="mt-1 text-[17px] font-bold text-text">{title || "عنوان الإعلان"}</h2>
                <div className="mt-2 space-y-2 text-sm leading-relaxed text-text">
                  {(body || "نص الإعلان يظهر هنا.").split(/\n{2,}/).map((para, i) => (
                    <p key={i} className="whitespace-pre-line">
                      {para}
                    </p>
                  ))}
                </div>
              </Card>
            </div>
          }
        >
          <SectionLabel>إلى</SectionLabel>
          {courses.isSuccess && onlyCourses && !announced.length && (
            <Notice>لا يمكنك نشر إعلانات الآن. اطلب من أستاذ المادة السماح للمعيد بالإعلان.</Notice>
          )}
          {onlyCourses && announced.length > 0 && <Card className="p-4">{pickCourse}</Card>}
          {!onlyCourses && (
            <Card className="divide-y divide-border-soft">
              {options.map((o) => (
                <label
                  key={o.key}
                  className="flex min-h-12 cursor-pointer items-center gap-3 px-4 text-sm text-text"
                >
                  <input
                    type="radio"
                    name="scope"
                    className="size-5 accent-[var(--color-primary)]"
                    checked={picked === o.key}
                    onChange={() => setPicked(o.key)}
                  />
                  {o.label}
                </label>
              ))}
              {announced.length > 0 && (
                <div>
                  <label className="flex min-h-12 cursor-pointer items-center gap-3 px-4 text-sm text-text">
                    <input
                      type="radio"
                      name="scope"
                      className="size-5 accent-[var(--color-primary)]"
                      checked={toCourse}
                      onChange={() => setPicked(COURSE)}
                    />
                    طلاب مادة محددة
                  </label>
                  {toCourse && <div className="px-4 pb-4">{pickCourse}</div>}
                </div>
              )}
            </Card>
          )}
          <SectionLabel>الإعلان</SectionLabel>
          <Card>
            <Field label="العنوان" value={title} onChange={(e) => setTitle(e.target.value)} />
            <TextArea label="النص" value={body} onChange={(e) => setBody(e.target.value)} />
          </Card>
          {save.isError && (
            <div className="mt-3">
              <Notice>{problemMessage(save.error)}</Notice>
            </div>
          )}
          {/* Wide screens: the actions at the end, sized to their text (a stretched button
              across 760px read as a banner). */}
          <div className="mt-4 flex gap-2 lg:justify-end">
            <Button
              variant="secondary"
              disabled={!option || !title || save.isPending}
              onClick={() => save.mutate(false)}
            >
              حفظ مسودة
            </Button>
            <Button
              className="flex-1 lg:flex-none lg:px-8"
              disabled={!option || !title || !body || save.isPending}
              why={option ? undefined : toCourse ? "اختر المادة" : "اختر من يصله الإعلان"}
              onClick={() => save.mutate(true)}
            >
              نشر الإعلان
            </Button>
          </div>
        </WithSide>
      </div>
    </PortalShell>
  );
}
