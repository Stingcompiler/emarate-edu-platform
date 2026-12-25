import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";

import { DepartmentSwitch } from "../../components/DepartmentSwitch";
import { PortalShell } from "../../components/PortalShell";
import {
  Avatar,
  Button,
  Card,
  Chip,
  FilterBar,
  Notice,
  problemMessage,
  SectionLabel,
} from "../../components/ui";
import { isWide } from "../../lib/media";
import { api, ok, everyPage } from "../../lib/api";
import { homeBack, useMe } from "../../lib/auth";
import { useCurrentTerm, useDepartment, useOfferings } from "../../lib/department";
import { can } from "../../lib/nav";
import { TeacherStatus, days, initials, counted, num } from "../../lib/reports";
import { count, N } from "../../lib/format";
import { useConfirm } from "../../components/Confirm";
import { ALL } from "../../components/Pager";
import { Select } from "../../components/Select";
import { useKept } from "../../lib/kept";
import { WhenEmpty } from "../../components/WhenEmpty";
import { ZONE } from "../../lib/time";

/** Board: DesktopDeptProfessors (desktop, list + detail); phone derived — list then detail. */
export function Members() {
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
  const metrics = useQuery({
    queryKey: ["reports", "teachers", "dash", id],
    enabled: !!id,
    queryFn: async () =>
      ok(await api.GET("/api/v1/reports/teachers", { params: { query: { department: id } } })) ??
      null,
  });
  const [filter, setFilter] = useKept("filter", "all", ["all", "teacher", "ta", "idle"]);
  const [picked, setPicked] = useState<string | null>(null);
  const courseOf = (user: string) =>
    (offerings.data ?? []).filter((o) => o.instructors.some((i) => i.user.public_id === user));
  // Staff are linked to programmes, as many as they teach in (owner, 2026-11-13): one row a
  // person, with their programmes; a teacher in one of them is listed as a teacher.
  type Link = NonNullable<typeof members.data>[number];
  const byUser = new Map<string, Link[]>();
  for (const m of members.data ?? [])
    byUser.set(m.user.public_id, [...(byUser.get(m.user.public_id) ?? []), m]);
  const all = [...byUser.values()].map((links) => ({
    ...links[0]!,
    kind: links.some((l) => l.kind === "teacher") ? ("teacher" as const) : ("ta" as const),
    links,
  }));
  const rows = all.filter((m) =>
    filter === "all"
      ? true
      : filter === "idle"
        ? !courseOf(m.user.public_id).length
        : m.kind === filter,
  );
  const metric = new Map((metrics.data?.rows ?? []).map((r) => [r.public_id, r]));
  // Large screens open the first member in the side panel rather than leaving it empty.
  const selected = all.find((m) => m.user.public_id === picked) ?? (isWide() ? rows[0] : undefined);
  const remove = useMutation({
    mutationFn: async (membership: number) => {
      const { error, response } = await api.DELETE(
        "/api/v1/departments/{department_id}/members/{membership_id}",
        { params: { path: { department_id: id!, membership_id: membership } } },
      );
      if (!response.ok) throw error;
    },
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["members"] });
    },
  });
  return (
    <PortalShell
      title={counted("الأساتذة والمعيدون", members.data && all.length)}
      subtitle={department?.name_ar}
      back={homeBack(me.data)}
    >
      <DepartmentSwitch />
      <FilterBar>
        <div className="flex flex-wrap gap-2">
          {(
            [
              ["all", `الكل ${num(all.length)}`],
              ["teacher", `أساتذة ${num(all.filter((m) => m.kind === "teacher").length)}`],
              ["ta", `معيدون ${num(all.filter((m) => m.kind === "ta").length)}`],
              ["idle", "بلا مواد"],
            ] as const
          ).map(([k, l]) => (
            <Chip key={k} active={filter === k} onClick={() => setFilter(k)}>
              {l}
            </Chip>
          ))}
        </div>
      </FilterBar>
      <div className="mt-4 lg:grid lg:grid-cols-[minmax(0,1fr)_360px] lg:items-start lg:gap-6">
        <Card className="divide-y divide-border-soft">
          {rows.map((m) => {
            const courses = courseOf(m.user.public_id);
            const t = metric.get(m.user.public_id);
            return (
              <button
                key={m.id}
                type="button"
                onClick={() => setPicked(m.user.public_id)}
                className={`flex w-full items-center gap-3 px-4 py-3 text-start hover:bg-surface-alt ${selected?.user.public_id === m.user.public_id ? "bg-primary-soft/40" : ""}`}
              >
                <Avatar text={initials(m.user.full_name_ar)} size="md" tone="primary" />
                <span className="min-w-0 flex-1">
                  <b className="block truncate text-sm text-text">{m.user.full_name_ar}</b>
                  {/* Course codes wrap on phones instead of being cut after the first one. */}
                  <span className="block text-xs text-text-muted sm:truncate">
                    {m.kind === "ta" ? "معيد" : "أستاذ"} ·{" "}
                    {courses.map((o) => o.course_detail.code).join(" · ") || "بلا مواد"}
                  </span>
                  <span className="block text-xs text-text-muted sm:truncate">
                    {m.links.map((l) => l.program_name ?? "القسم").join("، ")}
                  </span>
                </span>
                {t ? <TeacherStatus status={t.status} /> : null}
              </button>
            );
          })}
          {!rows.length && (
            <WhenEmpty of={[members, offerings]}>
              <p className="px-4 py-4 text-sm text-text-muted">لا أعضاء.</p>
            </WhenEmpty>
          )}
        </Card>
        <aside className="mt-6 space-y-4 lg:mt-0">
          {selected ? (
            <Card className="space-y-3 p-4">
              <div className="flex items-center gap-3">
                <Avatar text={initials(selected.user.full_name_ar)} size="lg" tone="primary" />
                <span className="min-w-0">
                  <b className="block text-text">{selected.user.full_name_ar}</b>
                  <span className="text-xs text-text-muted">
                    {selected.kind === "ta" ? "معيد" : "أستاذ"} · انضم{" "}
                    {new Date(selected.created_at).toLocaleDateString("ar-u-nu-latn", {
                      timeZone: ZONE,
                      month: "long",
                      year: "numeric",
                    })}{" "}
                    · <bdi>{selected.user.email}</bdi>
                  </span>
                </span>
              </div>
              {metric.get(selected.user.public_id) && (
                <div className="grid grid-cols-3 gap-2 text-center text-xs">
                  <span className="rounded-lg bg-surface-alt p-2">
                    <b className="block text-lg">
                      {num(metric.get(selected.user.public_id)!.offerings)}
                    </b>
                    مواد
                  </span>
                  <span className="rounded-lg bg-surface-alt p-2">
                    <b className="block text-lg">
                      {num(metric.get(selected.user.public_id)!.students)}
                    </b>
                    الطلاب
                  </span>
                  <span className="rounded-lg bg-surface-alt p-2">
                    <b className="block text-lg">
                      {days(metric.get(selected.user.public_id)!.grading_days)}
                    </b>
                    تصحيح
                  </span>
                </div>
              )}
              <SectionLabel>مواده هذا الفصل</SectionLabel>
              {courseOf(selected.user.public_id).map((o) => (
                <p key={o.id} className="text-sm">
                  <bdi className="font-mono text-xs text-text-muted">{o.course_detail.code}</bdi>{" "}
                  {o.course_detail.name_ar} · {count(o.enrolled_count, N.student)}
                </p>
              ))}
              {!courseOf(selected.user.public_id).length && (
                <p className="text-sm text-text-muted">لا مواد — أسند من «المواد والتعيينات».</p>
              )}
              <div className="flex flex-wrap gap-2 pt-2">
                <Link to={`/hr/teachers/${selected.user.public_id}`}>
                  <Button size="sm" variant="secondary">
                    تقرير الأداء
                  </Button>
                </Link>
              </div>
              <SectionLabel>برامجه في القسم</SectionLabel>
              {selected.links.map((l) => (
                <p key={l.id} className="flex items-center justify-between gap-2 text-sm">
                  <span className="min-w-0">
                    {l.program_name ?? "القسم كله"} · {l.kind === "ta" ? "معيد" : "أستاذ"}
                  </span>
                  {can(me.data, "membership.remove") && (
                    <Button
                      size="sm"
                      variant="ghost"
                      className="shrink-0 text-danger-strong"
                      disabled={remove.isPending}
                      onClick={async () =>
                        (await confirm({
                          title: `إزالة ${selected.user.full_name_ar} من «${l.program_name ?? "القسم"}»؟`,
                          body: "يُفك ارتباطه بهذا البرنامج ومواده المفتوحة فيه فقط؛ لا يُحذف حسابه.",
                          confirm: "إزالة",
                        })) && remove.mutate(l.id)
                      }
                    >
                      إزالة
                    </Button>
                  )}
                </p>
              ))}
              <p className="text-xs text-text-muted">
                الإزالة تفكّ ارتباطه بالبرنامج فقط؛ لا تحذف حسابه.
              </p>
              {remove.isError && <Notice>{problemMessage(remove.error)}</Notice>}
            </Card>
          ) : (
            <Card className="p-4 text-sm text-text-muted">اختر عضوًا لعرض مواده وأدائه.</Card>
          )}
          {can(me.data, "membership.manage") && id && <AddMember department={id} />}
        </aside>
      </div>
    </PortalShell>
  );
}

function AddMember({ department }: { department: number }) {
  const client = useQueryClient();
  const [q, setQ] = useState("");
  const [kind, setKind] = useState<"teacher" | "ta">("teacher");
  // The programme the person joins (owner, 2026-11-13); a department with one means that one.
  const programs = useQuery({
    queryKey: ["programs", department],
    queryFn: async () =>
      everyPage((page) =>
        api.GET("/api/v1/programs", { params: { query: { ...ALL, page, department } as never } }),
      ),
  });
  const [picked, setPicked] = useState("");
  const program = picked || (programs.data?.length === 1 ? String(programs.data[0]!.id) : "");
  const found = useQuery({
    queryKey: ["teachers-directory", q],
    enabled: q.trim().length >= 2,
    queryFn: async () =>
      ok(
        await api.GET("/api/v1/teachers-directory", { params: { query: { search: q.trim() } } }),
      ) ?? [],
  });
  const add = useMutation({
    mutationFn: async (user: string) => {
      const { data, error } = await api.POST("/api/v1/departments/{department_id}/members", {
        params: { path: { department_id: department } },
        body: { user, kind, program: program ? Number(program) : null },
      });
      if (!data) throw error;
    },
    onSuccess: () => {
      setQ("");
      void client.invalidateQueries({ queryKey: ["members"] });
    },
  });
  return (
    <Card className="space-y-2 p-4">
      <p className="font-semibold text-text">+ إضافة عضو</p>
      <div className="flex gap-2">
        <Chip active={kind === "teacher"} onClick={() => setKind("teacher")}>
          أستاذ
        </Chip>
        <Chip active={kind === "ta"} onClick={() => setKind("ta")}>
          معيد
        </Chip>
      </div>
      {(programs.data?.length ?? 0) > 1 && (
        <Select
          value={program}
          onChange={(e) => setPicked(e.target.value)}
          aria-label="البرنامج"
          className="block min-h-10 w-full rounded-md border border-border bg-surface px-3 text-sm"
        >
          <option value="">اختر البرنامج…</option>
          {(programs.data ?? []).map((p) => (
            <option key={p.id} value={p.id}>
              {p.name_ar}
            </option>
          ))}
        </Select>
      )}
      <input
        value={q}
        onChange={(e) => setQ(e.target.value)}
        placeholder="ابحث بالاسم أو البريد (حساب أستاذ موجود)"
        aria-label="ابحث بالاسم أو البريد"
        className="block min-h-10 w-full rounded-md border border-border bg-surface px-3 text-sm"
      />
      {(found.data ?? []).map((p) =>
        // Academic affairs is found too (review 2026-11-12); without the role chosen above they
        // cannot join yet, and the row says who grants it rather than failing on a tap.
        p.kinds.includes(kind) ? (
          <button
            key={p.public_id}
            type="button"
            onClick={() => add.mutate(p.public_id)}
            className="flex min-h-11 w-full items-center justify-between gap-3 rounded-md px-2 py-2 text-start text-sm hover:bg-surface-alt"
          >
            <span className="min-w-0">
              {p.full_name_ar} <bdi className="text-xs text-text-muted">{p.email}</bdi>
            </span>
            <span className="shrink-0 text-xs font-semibold text-primary">إضافة</span>
          </button>
        ) : (
          <div key={p.public_id} className="rounded-lg px-2 py-2 text-sm">
            <span className="block min-w-0">
              {p.full_name_ar} <bdi className="text-xs text-text-muted">{p.email}</bdi>
            </span>
            <span className="block text-xs text-warning-strong">
              لا يحمل دور «{kind === "teacher" ? "أستاذ" : "معيد"}» بعد: يمنحه مدير النظام أو أمين
              الشؤون العلمية من «المستخدمون»، ثم تضيفه هنا.
            </span>
          </div>
        ),
      )}
      {add.isError && <Notice>{problemMessage(add.error)}</Notice>}
      <p className="text-xs text-text-muted">حسابات الأساتذة الجدد ينشئها مدير النظام أو مشرفه.</p>
    </Card>
  );
}
