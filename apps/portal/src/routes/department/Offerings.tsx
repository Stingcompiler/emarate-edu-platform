import type { Schemas } from "@ecst/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus, Trash2, X } from "lucide-react";
import { Link } from "react-router";
import { useState } from "react";

import { DeleteEverythingDialog } from "../../components/DeleteEverything";
import { RequestDeletionDialog } from "../../components/RequestDeletion";
import { DepartmentSwitch } from "../../components/DepartmentSwitch";
import { PortalShell } from "../../components/PortalShell";
import { ProgramLevelSelects, useProgramLevelFilter } from "../../components/ProgramLevelFilter";
import {
  Button,
  Card,
  Chip,
  CodeTile,
  FilterBar,
  Labeled,
  Notice,
  problemMessage,
  SectionLabel,
  splitCode,
} from "../../components/ui";
import { api, ok, everyPage } from "../../lib/api";
import { homeBack, useMe } from "../../lib/auth";
import { useCurrentTerm, useDepartment, useOfferings } from "../../lib/department";
import { can } from "../../lib/nav";
import { counted, num } from "../../lib/reports";
import { ALL } from "../../components/Pager";
import {
  count,
  N,
  fromPlanSemester,
  levelSemester,
  planSemester,
  planSemesters,
} from "../../lib/format";
import { useConfirm } from "../../components/Confirm";
import { Select } from "../../components/Select";
import { branches, TrackPick } from "../../components/TrackPick";
import { useKept, useKeptText } from "../../lib/kept";
import { WhenEmpty } from "../../components/WhenEmpty";
import { nextSection, sectionsOf } from "../../lib/sections";
import { openCourse, OpenFromPlan, usePlanCourses } from "./OpenFromPlan";

type TaPermission = { ta_can_grade: boolean } | { ta_can_notify: boolean };

/** Board: DesktopDeptDashboard «المواد والتعيينات» — assign teachers from the same screen (docs/02 §4.15). */
export function Offerings() {
  const confirm = useConfirm();
  const me = useMe();
  const client = useQueryClient();
  const { id, department } = useDepartment();
  const term = useCurrentTerm();
  const offerings = useOfferings(id, term.data?.id);
  const members = useQuery({
    queryKey: ["members", id],
    enabled: !!id,
    queryFn: async () =>
      ok(
        await api.GET("/api/v1/departments/{department_id}/members", {
          params: { path: { department_id: id! } },
        }),
      ) ?? [],
  });
  const report = useQuery({
    queryKey: ["reports", "department", "dash", id],
    enabled: !!id,
    queryFn: async () =>
      ok(await api.GET("/api/v1/reports/department", { params: { query: { department: id } } })) ??
      null,
  });
  const canRemove = can(me.data, "courses.unassign");
  const [error, setError] = useState<unknown>(null);
  const refresh = () =>
    Promise.all([
      client.invalidateQueries({ queryKey: ["offerings"] }),
      client.invalidateQueries({ queryKey: ["courses"] }),
    ]);
  const canDelete = can(me.data, "courses.delete");
  // The system admin deletes a course with everything it holds — its offerings in every term,
  // their enrolments, results and coursework (owner, 2026-11-15).
  const deletesAll = can(me.data, "records.delete_all");
  const [deletingCourse, setDeletingCourse] = useState<number | null>(null);
  const [editing, setEditing] = useState<number | null>(null);
  const removeOffering = useMutation({
    mutationFn: async (o: { id: number; course: number }) => {
      const { error, response } = await api.DELETE("/api/v1/offerings/{id}", {
        params: { path: { id: o.id } },
      });
      // The course stays in its programme's plan (2026-12-25): it may have been opened from
      // there. «فتح مواد من الخطة» deletes it from the plan as well.
      if (!response.ok) throw error;
    },
    onSuccess: refresh,
    onError: (error, o) => {
      setError(error);
      // In use (students enrolled, results…): the head asks the system admin to delete it with
      // everything it holds (owner, 2026-11-15).
      setRefused(o.course);
    },
  });
  const asks = canDelete && !deletesAll;
  const [refused, setRefused] = useState<number | null>(null);
  const [asking, setAsking] = useState<number | null>(null);
  const assign = useMutation({
    mutationFn: async ({
      offering,
      user,
      role,
    }: {
      offering: number;
      user: string;
      role: "teacher" | "ta";
    }) => {
      const { data, error } = await api.POST("/api/v1/offerings/{id}/instructors", {
        params: { path: { id: offering } },
        body: { user, role },
      });
      if (!data) throw error;
    },
    onSuccess: refresh,
    onError: setError,
  });
  const unassign = useMutation({
    mutationFn: async ({ offering, instructor }: { offering: number; instructor: number }) => {
      const { error, response } = await api.DELETE(
        "/api/v1/offerings/{id}/instructors/{instructor_id}",
        { params: { path: { id: offering, instructor_id: String(instructor) } } },
      );
      if (!response.ok) throw error;
    },
    onSuccess: refresh,
    onError: setError,
  });
  // What the course's TA may do: grade, and announce to its students.
  const toggleTa = useMutation({
    mutationFn: async ({ offering, ...body }: { offering: number } & TaPermission) => {
      const params = { path: { id: offering } };
      const { data, error } =
        "ta_can_grade" in body
          ? await api.POST("/api/v1/offerings/{id}/ta-grading", { params, body })
          : await api.POST("/api/v1/offerings/{id}/ta-announcing", { params, body });
      if (!data) throw error;
    },
    onSuccess: refresh,
    onError: setError,
  });
  // The programme, its level and the semester (owner, 2026-11-15), before the other filters.
  const placement = useProgramLevelFilter(id);
  const all = offerings.data ?? [];
  const rows = all.filter((o) => placement.matches(o.course_detail));
  const stats = new Map((report.data?.rows ?? []).map((r) => [r.public_id, r]));
  // A course is taught by the staff linked to its programme (owner, 2026-11-13); those who
  // joined the department itself, before programmes, teach in any of them.
  const staffOf = (kind: "teacher" | "ta", program: number | null | undefined) => [
    ...new Map(
      (members.data ?? [])
        .filter(
          (m) => m.kind === kind && (m.program == null || program == null || m.program === program),
        )
        .map((m) => [m.user.public_id, m]),
    ).values(),
  ];
  // Search and filters above the table; on large screens they stay under the top bar.
  const [q, setQ] = useKeptText();
  // ?filter= (teacher | ta | behind), so the dashboard's «بلا أستاذ» row opens this list filtered.
  const [filter, setFilter] = useKept<keyof typeof FILTERS>("filter", "all", [
    "all",
    "teacher",
    "ta",
    "behind",
  ]);
  const behind = (o: (typeof rows)[number]) => {
    const s = stats.get(o.public_id);
    return !!s && s.lectures < s.planned / 2;
  };
  const FILTERS = {
    all: { label: "الكل", test: () => true },
    teacher: {
      label: "بلا أستاذ",
      test: (o: (typeof rows)[number]) => !o.instructors.some((i) => i.role === "teacher"),
    },
    ta: {
      label: "بلا معيد",
      test: (o: (typeof rows)[number]) => !o.instructors.some((i) => i.role === "ta"),
    },
    behind: { label: "محاضرات متأخرة", test: behind },
  };
  const needle = q.trim().toLowerCase();
  const shown = rows.filter(
    (o) =>
      FILTERS[filter].test(o) &&
      (!needle ||
        o.course_detail.code.toLowerCase().includes(needle) ||
        o.course_detail.name_ar.includes(q.trim()) ||
        o.instructors.some((i) => i.user.full_name_ar.includes(q.trim()))),
  );
  const manage = can(me.data, "courses.manage") && id && term.data;
  return (
    <PortalShell
      title={counted("المواد والتعيينات", offerings.data?.length)}
      subtitle={`${department?.name_ar ?? ""}${term.data ? ` · ${term.data.name_ar}` : ""}`}
      back={homeBack(me.data)}
    >
      <DepartmentSwitch />
      {deletingCourse != null && (
        <DeleteEverythingDialog
          kind="course"
          ids={[String(deletingCourse)]}
          onDone={refresh}
          onClose={() => setDeletingCourse(null)}
        />
      )}
      {error ? (
        <div className="mb-3 space-y-2">
          <Notice>{problemMessage(error)}</Notice>
          {asks && refused != null && (
            <Button
              size="sm"
              variant="secondary"
              className="text-danger-strong"
              onClick={() => setAsking(refused)}
            >
              اطلب حذفها مع كل ما يرتبط بها من مدير النظام
            </Button>
          )}
        </div>
      ) : null}
      {asking != null && (
        <RequestDeletionDialog
          kind="course"
          ids={[String(asking)]}
          what={all.find((o) => o.course_detail.id === asking)?.course_detail.name_ar ?? "المادة"}
          onSent={() => {
            setRefused(null);
            setError(null);
          }}
          onClose={() => setAsking(null)}
        />
      )}
      {/* Two rows (owner, 2026-11-16: the bar had grown into one wrapping line): what to look
          for — the search and the programme, level and semester — then the counters, with
          «مادة جديدة» at their end. */}
      <FilterBar className="mb-3 space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <input
            type="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="بحث برمز المادة أو اسمها أو الأستاذ"
            aria-label="بحث في المواد"
            className="min-h-10 w-full rounded-full border border-border-soft bg-surface px-4 text-sm sm:max-w-sm sm:min-w-60 sm:flex-1"
          />
          <ProgramLevelSelects
            filter={placement}
            withoutProgramme={all.some((o) => o.course_detail.program == null)}
          />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {(Object.keys(FILTERS) as (keyof typeof FILTERS)[]).map((k) => (
            <Chip key={k} active={filter === k} onClick={() => setFilter(k)}>
              {FILTERS[k].label} {num(rows.filter(FILTERS[k].test).length)}
            </Chip>
          ))}
          {manage && (
            <span className="flex flex-wrap gap-2 sm:ms-auto">
              <Button
                size="sm"
                variant="secondary"
                onClick={() =>
                  document.getElementById("open-from-plan")?.scrollIntoView({ block: "center" })
                }
              >
                فتح من الخطة
              </Button>
              <Button
                size="sm"
                variant="secondary"
                onClick={() => {
                  const form = document.getElementById("new-offering");
                  form?.scrollIntoView({ block: "center" });
                  form?.querySelector<HTMLInputElement>("input")?.focus({ preventScroll: true });
                }}
              >
                <Plus size={16} aria-hidden />
                مادة جديدة
              </Button>
            </span>
          )}
        </div>
      </FilterBar>
      <Card className="divide-y divide-border-soft">
        <div className="hidden grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_minmax(0,1fr)_70px_80px_72px] gap-3 bg-surface-alt px-4 py-2 text-xs text-text-muted xl:grid">
          <span>المادة</span>
          <span>الأستاذ</span>
          <span>المعيد</span>
          <span>الطلاب</span>
          <span>المحاضرات</span>
          <span className="sr-only">إجراءات</span>
        </div>
        {shown.map((o) => {
          const teacher = o.instructors.find((i) => i.role === "teacher");
          const ta = o.instructors.find((i) => i.role === "ta");
          const s = stats.get(o.public_id);
          const [top, bottom] = splitCode(o.course_detail.code);
          return (
            <div
              key={o.id}
              data-level={o.course_detail.default_level ?? 1}
              data-semester={o.course_detail.default_term_order ?? 1}
              data-program={o.course_detail.program ?? ""}
              className="grid gap-3 px-4 py-3 text-sm xl:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_minmax(0,1fr)_70px_80px_72px] xl:items-center"
            >
              <span className="flex items-center gap-3">
                <CodeTile top={top} bottom={bottom} />
                <span className="min-w-0">
                  <Link
                    to={`/courses/${o.id}`}
                    className="tap-44 block truncate font-bold text-text hover:text-primary"
                  >
                    {o.course_detail.name_ar}
                  </Link>
                  <span className="text-xs text-text-muted">
                    شعبة <bdi>{o.section}</bdi> ·{" "}
                    {levelSemester(
                      o.course_detail.default_level,
                      o.course_detail.default_term_order,
                    )}
                  </span>
                  <span className="block text-xs text-text-muted">
                    {o.course_detail.program_name ?? "بلا برنامج — عدّل المادة لتحديد برنامجها"}
                    {o.course_detail.tracks.length > 0 &&
                      ` · تخصص ${o.course_detail.tracks.map((t) => t.name_ar).join(" و")}`}
                  </span>
                </span>
              </span>
              <Slot
                label="الأستاذ"
                current={teacher}
                options={staffOf("teacher", o.course_detail.program).map((m) => ({
                  id: m.user.public_id,
                  name: m.user.full_name_ar,
                }))}
                onAssign={(user) =>
                  !assign.isPending && assign.mutate({ offering: o.id, user, role: "teacher" })
                }
                onRemove={
                  canRemove && teacher
                    ? () =>
                        !unassign.isPending &&
                        unassign.mutate({ offering: o.id, instructor: teacher.id })
                    : undefined
                }
              />
              <div>
                <Slot
                  label="المعيد"
                  current={ta}
                  options={staffOf("ta", o.course_detail.program).map((m) => ({
                    id: m.user.public_id,
                    name: m.user.full_name_ar,
                  }))}
                  onAssign={(user) =>
                    !assign.isPending && assign.mutate({ offering: o.id, user, role: "ta" })
                  }
                  onRemove={
                    canRemove && ta
                      ? () =>
                          !unassign.isPending &&
                          unassign.mutate({ offering: o.id, instructor: ta.id })
                      : undefined
                  }
                />
                {ta && (
                  <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-xs text-text-muted">
                    <label className="flex items-center gap-1.5">
                      <input
                        type="checkbox"
                        checked={!!o.ta_can_grade}
                        disabled={toggleTa.isPending}
                        onChange={(e) =>
                          toggleTa.mutate({ offering: o.id, ta_can_grade: e.target.checked })
                        }
                      />
                      تفويض التصحيح
                    </label>
                    <label className="flex items-center gap-1.5">
                      <input
                        type="checkbox"
                        checked={!!o.ta_can_notify}
                        disabled={toggleTa.isPending}
                        onChange={(e) =>
                          toggleTa.mutate({ offering: o.id, ta_can_notify: e.target.checked })
                        }
                      />
                      إذن الإعلان
                    </label>
                  </div>
                )}
              </div>
              {/* Phones: students, lectures and actions share one row (compact cards,
                  review 2026-09-29 PR 7); from xl they are the table's own cells. */}
              <div className="flex items-center gap-3 xl:contents">
                <span className="text-xs text-text-muted xl:text-sm xl:text-text">
                  <span className="hidden xl:inline">{num(o.enrolled_count)}</span>
                  <span className="xl:hidden">{count(o.enrolled_count, N.student)}</span>
                </span>
                <span
                  className={`text-xs xl:text-sm ${s && s.lectures < s.planned / 2 ? "font-semibold text-danger-strong" : "text-text-muted xl:text-text"}`}
                >
                  {s ? `${num(s.lectures)}/${num(s.planned)}` : "—"}
                  <span className="xl:hidden"> محاضرات</span>
                </span>
                <span className="ms-auto flex items-center gap-1 xl:ms-0 xl:justify-end">
                  {manage && (
                    <button
                      type="button"
                      aria-label={`تعديل ${o.course_detail.name_ar}`}
                      aria-expanded={editing === o.id}
                      onClick={() => setEditing(editing === o.id ? null : o.id)}
                      className="grid size-9 place-items-center rounded-full text-text-muted hover:bg-surface-alt hover:text-primary"
                    >
                      <Pencil size={15} aria-hidden />
                    </button>
                  )}
                  {canDelete && (
                    <button
                      type="button"
                      aria-label={`حذف ${o.course_detail.name_ar}`}
                      onClick={async () =>
                        deletesAll
                          ? setDeletingCourse(o.course_detail.id)
                          : (await confirm({
                              title: `إزالة «${o.course_detail.name_ar}» من هذا الفصل؟`,
                              body: `شعبة ${o.section}. تبقى المادة في خطة البرنامج. لا تُزال مادة عليها تسجيل طلاب — يرفضها النظام.`,
                              confirm: "إزالة من الفصل",
                            })) && removeOffering.mutate({ id: o.id, course: o.course_detail.id })
                      }
                      className="grid size-9 place-items-center rounded-full text-text-muted hover:bg-surface-alt hover:text-danger-strong"
                    >
                      <Trash2 size={15} aria-hidden />
                    </button>
                  )}
                </span>
              </div>
              {editing === o.id && (
                <EditOffering
                  offering={o}
                  department={id!}
                  onDone={() => {
                    setEditing(null);
                    refresh();
                  }}
                />
              )}
            </div>
          );
        })}
        {!all.length ? (
          <WhenEmpty of={offerings}>
            <p className="px-4 py-5 text-sm text-text-muted">لا مواد في هذا الفصل.</p>
          </WhenEmpty>
        ) : (
          !shown.length && (
            <p className="px-4 py-5 text-sm text-text-muted">لا مواد تطابق البحث أو التصفية.</p>
          )
        )}
      </Card>
      {manage && offerings.isSuccess && (
        <OpenFromPlan
          key={id}
          department={id}
          term={term.data!.id}
          termOrder={term.data!.order === 2 ? 2 : 1}
          offerings={all}
          matches={placement.matches}
          canDelete={canDelete}
          onDeleteWithEverything={deletesAll ? setDeletingCourse : undefined}
        />
      )}
      {manage && (
        <NewOffering
          department={id}
          term={term.data!.id}
          termOrder={term.data!.order}
          offerings={all}
          onDone={refresh}
        />
      )}
    </PortalShell>
  );
}

function Slot({
  label,
  current,
  options,
  onAssign,
  onRemove,
}: {
  label: string;
  current?: { user: { full_name_ar: string } };
  options: { id: string; name: string }[];
  onAssign: (user: string) => void;
  onRemove?: () => void;
}) {
  if (current)
    return (
      <span className="flex items-center gap-2">
        <span className="min-w-0 flex-1 truncate">
          <span className="text-xs text-text-muted xl:hidden">{label}: </span>
          {current.user.full_name_ar}
        </span>
        {onRemove && (
          <button
            type="button"
            aria-label={`إزالة ${label}`}
            onClick={onRemove}
            className="grid size-10 place-items-center rounded-full text-text-muted hover:bg-surface-alt hover:text-danger-strong lg:size-7"
          >
            <X size={14} aria-hidden />
          </button>
        )}
      </span>
    );
  return (
    <Select
      aria-label={`تعيين ${label}`}
      value=""
      onChange={(e) => e.target.value && onAssign(e.target.value)}
      className="min-h-9 w-full rounded-md border border-dashed border-border bg-surface px-2 text-xs text-primary"
    >
      <option value="">+ تعيين {label}</option>
      {options.map((o) => (
        <option key={o.id} value={o.id}>
          {o.name}
        </option>
      ))}
    </Select>
  );
}

type CourseSummary = Schemas["CourseSummary"];

/** Correct a course's details and its section in place (courses.manage, owner 2026-09-29). */
function EditOffering({
  offering,
  department,
  onDone,
}: {
  offering: { id: number; section: string; course_detail: CourseSummary };
  department: number;
  onDone: () => void;
}) {
  const c = offering.course_detail;
  // A course from before programmes owned them is given its programme here (owner,
  // 2026-11-13); one that has a programme keeps it.
  const programs = useQuery({
    queryKey: ["programs", department],
    queryFn: async () =>
      everyPage((page) =>
        api.GET("/api/v1/programs", { params: { query: { ...ALL, page, department } as never } }),
      ),
  });
  const [program, setProgram] = useState("");
  const [f, setF] = useState({
    code: c.code,
    name_ar: c.name_ar,
    credit_hours: c.credit_hours ?? 3,
    default_level: c.default_level ?? 1,
    default_term_order: c.default_term_order ?? 1,
    section: offering.section,
    tracks: c.tracks.map((t) => t.id),
  });
  const mine = programs.data?.find((p) => p.id === (c.program ?? Number(program)));
  const branched = branches(mine, planSemester(f.default_level, f.default_term_order));
  const save = useMutation({
    mutationFn: async () => {
      const course = await api.PATCH("/api/v1/courses/{id}", {
        params: { path: { id: c.id } },
        body: {
          code: f.code.trim().toUpperCase(),
          name_ar: f.name_ar.trim(),
          credit_hours: f.credit_hours,
          default_level: f.default_level,
          default_term_order: f.default_term_order,
          ...(program ? { program: Number(program) } : {}),
          // Moved before the tracks start, it is for every student again.
          ...(mine ? { tracks: branched ? f.tracks : [] } : {}),
        } as never,
      });
      if (!course.data) throw course.error;
      if (f.section.trim() !== offering.section) {
        const section = await api.PATCH("/api/v1/offerings/{id}", {
          params: { path: { id: offering.id } },
          body: { section: f.section.trim() } as never,
        });
        if (!section.data) throw section.error;
      }
    },
    onSuccess: onDone,
  });
  const input = "min-h-10 rounded-md border border-border bg-surface px-3 text-sm";
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate();
      }}
      className="col-span-full grid gap-2 rounded-md bg-surface-alt p-3 sm:grid-cols-[110px_minmax(0,1fr)_90px_190px_70px_auto]"
    >
      <Labeled label="رمز المادة">
        <input
          dir="ltr"
          value={f.code}
          onChange={(e) => setF({ ...f, code: e.target.value })}
          className={input}
        />
      </Labeled>
      <Labeled label="اسم المادة">
        <input
          value={f.name_ar}
          onChange={(e) => setF({ ...f, name_ar: e.target.value })}
          className={input}
        />
      </Labeled>
      <label className="flex items-center gap-1 text-xs text-text-muted">
        ساعات
        <input
          type="number"
          min={1}
          max={12}
          value={f.credit_hours}
          onChange={(e) => setF({ ...f, credit_hours: Number(e.target.value) })}
          className="w-12 rounded-md border border-border bg-surface px-1 py-1"
        />
      </label>
      <PlanSemesterPick
        levels={5}
        level={f.default_level}
        order={f.default_term_order}
        onChange={(level, order) => setF({ ...f, default_level: level, default_term_order: order })}
      />
      {c.program == null && (
        <Labeled label="البرنامج">
          <Select
            value={program}
            onChange={(e) => setProgram(e.target.value)}
            className={`${input} w-full min-w-0`}
          >
            <option value="">اختر البرنامج…</option>
            {(programs.data ?? []).map((p) => (
              <option key={p.id} value={p.id}>
                {p.name_ar}
              </option>
            ))}
          </Select>
        </Labeled>
      )}
      <Labeled label="الشعبة">
        <input
          dir="ltr"
          value={f.section}
          onChange={(e) => setF({ ...f, section: e.target.value })}
          className={input}
        />
      </Labeled>
      {mine && branched && (
        <TrackPick program={mine} value={f.tracks} onChange={(tracks) => setF({ ...f, tracks })} />
      )}
      <Button type="submit" disabled={!f.code.trim() || !f.name_ar.trim() || save.isPending}>
        حفظ
      </Button>
      {save.isError && (
        <div className="col-span-full">
          <Notice>{problemMessage(save.error)}</Notice>
        </div>
      )}
    </form>
  );
}

function NewOffering({
  department,
  term,
  termOrder,
  offerings,
  onDone,
}: {
  department: number;
  term: number;
  offerings: { course: number; section: string }[];
  /** The term's semester: a course added now defaults to it. */
  termOrder: number;
  onDone: () => void;
}) {
  const programs = useQuery({
    queryKey: ["programs", department],
    queryFn: async () =>
      everyPage((page) =>
        api.GET("/api/v1/programs", { params: { query: { ...ALL, page, department } as never } }),
      ),
  });
  const [f, setF] = useState({
    code: "",
    name_ar: "",
    credit_hours: 3,
    default_level: 1,
    default_term_order: termOrder === 2 ? 2 : 1,
    program: "",
    section: "A",
    tracks: [] as number[],
  });
  // A department with one programme means that one; with several, the head picks.
  const only = programs.data?.length === 1 ? String(programs.data[0]!.id) : "";
  const program = f.program || only;
  const mine = programs.data?.find((p) => String(p.id) === program);
  const branched = branches(mine, planSemester(f.default_level, f.default_term_order));
  const create = useMutation({
    mutationFn: async () => {
      const course = await api.POST("/api/v1/courses", {
        body: {
          code: f.code.trim().toUpperCase(),
          name_ar: f.name_ar,
          credit_hours: f.credit_hours,
          default_level: f.default_level,
          default_term_order: f.default_term_order,
          // A course belongs to one programme (owner, 2026-11-13); its department follows.
          program: Number(program),
          tracks: branched ? f.tracks : [],
        } as never,
      });
      if (!course.data) throw course.error;
      const offering = await api.POST("/api/v1/offerings", {
        body: { course: course.data.id, term, section: f.section } as never,
      });
      if (!offering.data) throw offering.error;
    },
    onSuccess: () => {
      setF({ ...f, code: "", name_ar: "" });
      onDone();
    },
  });
  // A code the plan already has is not a new course: offered as a section of the one there.
  const plan = usePlanCourses(department);
  const code = f.code.trim().toUpperCase();
  const there = code
    ? plan.data?.find((c) => String(c.program) === program && c.code.toUpperCase() === code)
    : undefined;
  const open = useMutation({
    mutationFn: (course: number) => openCourse(course, term, offerings),
    onSuccess: () => {
      create.reset();
      setF({ ...f, code: "", name_ar: "" });
      onDone();
    },
  });
  const input = "min-h-10 rounded-md border border-border bg-surface px-3 text-sm";
  return (
    <section id="new-offering" className="mt-6">
      <SectionLabel>مادة جديدة هذا الفصل</SectionLabel>
      <Card className="grid gap-2 p-4 sm:grid-cols-[110px_minmax(0,1fr)_minmax(0,1fr)_90px_190px_70px_auto]">
        <input
          dir="ltr"
          value={f.code}
          onChange={(e) => setF({ ...f, code: e.target.value })}
          placeholder="IT305"
          aria-label="رمز المادة"
          className={input}
        />
        <input
          value={f.name_ar}
          onChange={(e) => setF({ ...f, name_ar: e.target.value })}
          placeholder="اسم المادة"
          aria-label="اسم المادة"
          className={input}
        />
        <Labeled label="البرنامج">
          <Select
            value={program}
            onChange={(e) => setF({ ...f, program: e.target.value, tracks: [] })}
            className={`${input} w-full min-w-0`}
          >
            <option value="">اختر البرنامج…</option>
            {(programs.data ?? []).map((p) => (
              <option key={p.id} value={p.id}>
                {p.name_ar}
              </option>
            ))}
          </Select>
        </Labeled>
        <label className="flex items-center gap-1 text-xs text-text-muted">
          ساعات
          <input
            type="number"
            min={1}
            max={12}
            value={f.credit_hours}
            onChange={(e) => setF({ ...f, credit_hours: Number(e.target.value) })}
            className="w-12 rounded-md border border-border px-1 py-1"
          />
        </label>
        <PlanSemesterPick
          levels={mine?.levels_count ?? 5}
          level={f.default_level}
          order={f.default_term_order}
          onChange={(level, order) =>
            setF({ ...f, default_level: level, default_term_order: order })
          }
        />
        <input
          dir="ltr"
          value={f.section}
          onChange={(e) => setF({ ...f, section: e.target.value })}
          aria-label="الشعبة"
          className={input}
        />
        {mine && branched && (
          <TrackPick
            program={mine}
            value={f.tracks}
            onChange={(tracks) => setF({ ...f, tracks })}
          />
        )}
        <Button
          disabled={!f.code.trim() || !f.name_ar.trim() || !program || !!there || create.isPending}
          onClick={() => create.mutate()}
        >
          <Plus size={16} aria-hidden /> إضافة
        </Button>
      </Card>
      {there && (
        <div className="mt-2">
          <Notice tone="info">
            <span className="flex flex-wrap items-center gap-2">
              <span>
                «{there.name_ar}» موجودة بهذا الرمز في خطة البرنامج
                {sectionsOf(there.id, offerings).length > 0 && (
                  <>
                    ، ومفتوحة هذا الفصل: شعبة{" "}
                    <bdi>{sectionsOf(there.id, offerings).join("، ")}</bdi>
                  </>
                )}
                .
              </span>
              <Button
                size="sm"
                variant="secondary"
                disabled={open.isPending}
                onClick={() => open.mutate(there.id)}
              >
                افتحها شعبة <bdi>{nextSection(there.id, offerings)}</bdi>
              </Button>
            </span>
          </Notice>
        </div>
      )}
      {(open.isError || (create.isError && !there)) && (
        <div className="mt-2">
          <Notice>{problemMessage(open.error ?? create.error)}</Notice>
        </div>
      )}
    </section>
  );
}

/** The plan's semester (1–10) of a course; it carries the level (owner, 2026-11-07). */
function PlanSemesterPick({
  levels,
  level,
  order,
  onChange,
}: {
  levels: number;
  level: number;
  order: number;
  onChange: (level: number, order: 1 | 2) => void;
}) {
  return (
    <label className="flex items-center gap-1 text-xs text-text-muted">
      الفصل
      <Select
        aria-label="الفصل الدراسي"
        value={planSemester(level, order)}
        onChange={(e) => {
          const picked = fromPlanSemester(Number(e.target.value));
          onChange(picked.level, picked.semester);
        }}
        className="min-h-10 min-w-0 flex-1 rounded-md border border-border bg-surface px-1 py-1 text-text"
      >
        {planSemesters(levels).map((x) => (
          <option key={x.n} value={x.n}>
            {x.label}
          </option>
        ))}
      </Select>
    </label>
  );
}
