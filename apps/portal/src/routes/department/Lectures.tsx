import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Eye, EyeOff, Pencil, Plus, Trash2 } from "lucide-react";
import { Link } from "react-router";

import { DepartmentSwitch } from "../../components/DepartmentSwitch";
import { PortalShell } from "../../components/PortalShell";
import { ProgramLevelSelects, useProgramLevelFilter } from "../../components/ProgramLevelFilter";
import {
  Card,
  CodeTile,
  FilterBar,
  SectionLabel,
  StatusBadge,
  WithSide,
  splitCode,
} from "../../components/ui";
import { api, ok } from "../../lib/api";
import { homeBack, useMe } from "../../lib/auth";
import { useCurrentTerm, useDepartment, useOfferings } from "../../lib/department";
import { when, count, N } from "../../lib/format";
import { lectureGoesWith, useLectures } from "../../lib/learning";
import { can } from "../../lib/nav";
import { Bars, Kpi, counted, num, weeklyTitle } from "../../lib/reports";
import { useConfirm } from "../../components/Confirm";
import { Select } from "../../components/Select";
import { useKeptNumber, useKeptText } from "../../lib/kept";
import { WhenEmpty } from "../../components/WhenEmpty";

/**
 * «المحاضرات»: the department's lectures by course with publish state. The manager and
 * supervisor add, edit and publish lectures in every course of the department; delete is
 * manager-only (owner 2026-09-29: full control of the department). Large screens add figures, a
 * search, the upload trend and each course's published share beside the list (board
 * DesktopDeptLectures, review 2026-09-29 PR 7) — additions only (docs/02 D20).
 */
export function DepartmentLectures() {
  const confirm = useConfirm();
  const me = useMe();
  const client = useQueryClient();
  const { id, department } = useDepartment();
  const term = useCurrentTerm();
  const offerings = useOfferings(id, term.data?.id);
  const placement = useProgramLevelFilter(id);
  const lectures = useLectures("all");
  const remove = useMutation({
    mutationFn: async (publicId: string) => {
      const { error, response } = await api.DELETE("/api/v1/lectures/{public_id}", {
        params: { path: { public_id: publicId } },
      });
      if (!response.ok) throw error;
    },
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["lectures"] });
      void client.invalidateQueries({ queryKey: ["assignments"] });
    },
  });
  const canDelete = can(me.data, "learning.delete");
  const canManage = can(me.data, "learning.manage");
  const publish = useMutation({
    mutationFn: async ({ publicId, on }: { publicId: string; on: boolean }) => {
      const path = { params: { path: { public_id: publicId } } };
      const { error, response } = on
        ? await api.POST("/api/v1/lectures/{public_id}/publish", path)
        : await api.POST("/api/v1/lectures/{public_id}/unpublish", path);
      if (!response.ok) throw error;
    },
    onSuccess: () => client.invalidateQueries({ queryKey: ["lectures"] }),
  });
  const total = (lectures.data ?? []).filter((l) =>
    (offerings.data ?? []).some((o) => o.id === l.offering),
  );
  // Added for large screens (board DesktopDeptLectures; the page's own flow is unchanged):
  // figures, a search, the 8-week upload trend and each course's published share.
  const [q, setQ] = useKeptText();
  const [course, setCourse] = useKeptNumber("course");
  const now = Date.now();
  const DAY = 86_400_000;
  const published = total.filter((l) => l.is_published);
  const withKind = (kind: string) =>
    published.filter((l) => l.resources.some((r) => r.kind === kind)).length;
  const recent = published.filter(
    (l) => l.published_at && now - new Date(l.published_at).getTime() < 30 * DAY,
  ).length;
  // Until both lists arrive the figures are unknown, not zero.
  const known = !!(lectures.data && offerings.data) || undefined;
  const latest = published
    .map((l) => l.published_at ?? "")
    .sort()
    .at(-1);
  const weeks = Array.from({ length: 8 }, (_, i) => {
    const end = now - (7 - i) * 7 * DAY;
    return published.filter((l) => {
      const at = l.published_at ? new Date(l.published_at).getTime() : 0;
      return at > end - 7 * DAY && at <= end;
    }).length;
  });
  const coverage = (offerings.data ?? [])
    .map((o) => {
      const mine = total.filter((l) => l.offering === o.id);
      return {
        id: o.id,
        name: o.course_detail.name_ar,
        done: mine.filter((l) => l.is_published).length,
        all: mine.length,
      };
    })
    .sort((a, b) => a.done - b.done);
  // The programme, its level and the semester (owner, 2026-11-15), then the course.
  const placed = (offerings.data ?? []).filter((o) => placement.matches(o.course_detail));
  const shown = placed.filter((o) => course === undefined || o.id === course);
  const matches = (title: string) => !q.trim() || title.includes(q.trim());
  return (
    <PortalShell
      title={counted("المحاضرات", known && total.length)}
      subtitle={`${department?.name_ar ?? ""}${known ? ` · ${num(published.length)} منشورة` : ""}`}
      back={homeBack(me.data)}
    >
      <DepartmentSwitch />
      <div className="tile-tints mb-4 grid grid-cols-2 gap-3 lg:grid-cols-5">
        <Kpi
          value={num(known && published.length)}
          label="محاضرة منشورة"
          note={known && `+${num(recent)} في 30 يومًا`}
        />
        <Kpi
          value={num(known && withKind("video"))}
          label="بفيديو"
          note={
            published.length
              ? `${num(Math.round((100 * withKind("video")) / published.length))}٪`
              : undefined
          }
        />
        <Kpi
          value={num(known && withKind("file"))}
          label="بملفات"
          note={
            published.length
              ? `${num(Math.round((100 * withKind("file")) / published.length))}٪`
              : undefined
          }
        />
        <Kpi value={num(known && total.length - published.length)} label="مسودة" />
        {/* The fifth tile takes the whole row on phones instead of sitting alone in half. */}
        <div className="col-span-2 lg:col-span-1">
          <Kpi value={latest ? when(latest) : "—"} label="آخر رفع" />
        </div>
      </div>
      <FilterBar className="mb-4">
        <div className="flex flex-wrap items-center gap-2">
          <ProgramLevelSelects
            filter={placement}
            withoutProgramme={(offerings.data ?? []).some((o) => o.course_detail.program == null)}
          />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="بحث بعنوان المحاضرة"
            aria-label="بحث بعنوان المحاضرة"
            className="block min-h-10 w-full rounded-full border border-border-soft bg-surface px-4 text-sm sm:max-w-sm"
          />
          <Select
            value={course ?? "all"}
            onChange={(e) =>
              setCourse(e.target.value === "all" ? undefined : Number(e.target.value))
            }
            aria-label="المادة"
            className="min-h-10 rounded-full border border-border-soft bg-surface px-3 text-sm"
          >
            <option value="all">كل المواد</option>
            {placed.map((o) => (
              <option key={o.id} value={o.id}>
                {o.course_detail.code} · {o.course_detail.name_ar}
              </option>
            ))}
          </Select>
        </div>
      </FilterBar>
      <WithSide
        side={
          <>
            <Card className="p-4">
              <h2 className="mb-3 text-sm font-semibold text-text">{weeklyTitle(weeks)}</h2>
              <Bars
                values={weeks}
                labels={weeks.map((_, i) => num(i + 1))}
                caption="محاضرات منشورة كل أسبوع · الأخير = هذا الأسبوع"
              />
            </Card>
            <Card className="p-4">
              <h2 className="mb-2 text-sm font-semibold text-text">حسب المادة — المنشور</h2>
              <ul className="divide-y divide-border-soft text-sm">
                {coverage.map((c) => (
                  <li key={c.id} className="flex items-center gap-2 py-2">
                    <span
                      className={`min-w-0 flex-1 truncate ${c.done === 0 ? "text-danger-strong" : "text-text"}`}
                    >
                      {c.name}
                    </span>
                    <span className="h-1.5 w-20 overflow-hidden rounded-full bg-surface-alt">
                      <span
                        className="motion-grow block h-full rounded-full bg-primary"
                        style={{ width: c.all ? `${(100 * c.done) / c.all}%` : "0%" }}
                      />
                    </span>
                    <b className="w-10 text-end text-xs">
                      {num(c.done)}/{num(c.all)}
                    </b>
                  </li>
                ))}
              </ul>
            </Card>
          </>
        }
      >
        <div className="grid grid-cols-[minmax(0,1fr)] gap-4 2xl:grid-cols-2">
          {shown.map((o) => {
            const mine = (lectures.data ?? [])
              .filter((l) => l.offering === o.id && matches(l.title_ar))
              .sort((a, b) => (a.order ?? 0) - (b.order ?? 0));
            if (q.trim() && !mine.length) return null;
            const [top, bottom] = splitCode(o.course_detail.code);
            return (
              <section
                key={o.id}
                data-level={o.course_detail.default_level ?? 1}
                data-semester={o.course_detail.default_term_order ?? 1}
                data-program={o.course_detail.program ?? ""}
              >
                <div className="flex items-center gap-2">
                  <SectionLabel>
                    <Link
                      to={`/courses/${o.id}`}
                      className="inline-flex items-center gap-2 hover:text-primary"
                    >
                      <CodeTile top={top} bottom={bottom} /> {o.course_detail.name_ar} ·{" "}
                      {num(mine.filter((l) => l.is_published).length)}/{num(mine.length)}
                    </Link>
                  </SectionLabel>
                  {canManage && (
                    <Link
                      to={`/lectures/new?offering=${o.id}`}
                      className="ms-auto inline-flex min-h-9 items-center gap-1 rounded-full px-3 text-sm font-semibold text-primary hover:bg-surface-alt"
                    >
                      <Plus size={15} aria-hidden />
                      محاضرة
                    </Link>
                  )}
                </div>
                <Card className="divide-y divide-border-soft">
                  {mine.map((l) => (
                    <div
                      key={l.public_id}
                      className="flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2.5 text-sm"
                    >
                      {/* Phones: the title takes the whole line and the state and actions sit
                          under it (they cut the title to a few letters beside them). */}
                      <Link
                        to={`/lectures/${l.public_id}`}
                        className="min-w-0 basis-full hover:text-primary sm:flex-1 sm:basis-0"
                      >
                        <b className="line-clamp-2 sm:block sm:truncate">{l.title_ar}</b>
                        <span className="text-xs text-text-muted">
                          {l.resources.length
                            ? `${count(l.resources.length, N.resource)}`
                            : "بلا موارد"}
                          {l.published_at ? ` · ${when(l.published_at)}` : ""}
                          {l.is_published && l.views_count != null
                            ? ` · ${l.views_count ? `فتحها ${count(l.views_count, N.student)}` : "لم يفتحها أحد بعد"}`
                            : ""}
                        </span>
                      </Link>
                      <span className="ms-auto flex items-center gap-1">
                        <StatusBadge
                          status={l.is_published ? "published" : "draft"}
                          label={l.is_published ? "منشورة" : "مسودة"}
                        />
                        {canManage && (
                          <>
                            <button
                              type="button"
                              aria-label={l.is_published ? "إلغاء نشر المحاضرة" : "نشر المحاضرة"}
                              title={l.is_published ? "إلغاء النشر" : "نشر"}
                              onClick={() =>
                                publish.mutate({ publicId: l.public_id, on: !l.is_published })
                              }
                              disabled={publish.isPending}
                              className="tap-44 disabled:opacity-60 grid size-10 place-items-center sm:size-8 rounded-full text-text-muted hover:bg-surface-alt hover:text-primary"
                            >
                              {l.is_published ? (
                                <EyeOff size={15} aria-hidden />
                              ) : (
                                <Eye size={15} aria-hidden />
                              )}
                            </button>
                            <Link
                              to={`/lectures/${l.public_id}/edit`}
                              aria-label="تعديل المحاضرة"
                              className="tap-44 grid size-10 place-items-center sm:size-8 rounded-full text-text-muted hover:bg-surface-alt hover:text-primary"
                            >
                              <Pencil size={15} aria-hidden />
                            </Link>
                          </>
                        )}
                        {canDelete && (
                          <button
                            type="button"
                            aria-label="حذف المحاضرة"
                            onClick={async () => {
                              // What goes with it (owner, 2026-11-16: «حذف محاضرة يحذف كل ما
                              // بها»), counted by the server on the lecture's own page.
                              const holds = ok(
                                await api.GET("/api/v1/lectures/{public_id}", {
                                  params: { path: { public_id: l.public_id } },
                                }),
                              )?.can;
                              if (
                                await confirm({
                                  title: `حذف «${l.title_ar}»؟`,
                                  body: lectureGoesWith(holds),
                                  confirm: "حذف المحاضرة",
                                })
                              )
                                remove.mutate(l.public_id);
                            }}
                            className="grid size-10 place-items-center sm:size-8 text-danger-strong"
                          >
                            <Trash2 size={15} aria-hidden />
                          </button>
                        )}
                      </span>
                    </div>
                  ))}
                  {!mine.length && (
                    <WhenEmpty of={lectures}>
                      <p className="px-4 py-3 text-sm text-text-muted">لا محاضرات.</p>
                    </WhenEmpty>
                  )}
                </Card>
              </section>
            );
          })}
        </div>
      </WithSide>
    </PortalShell>
  );
}
