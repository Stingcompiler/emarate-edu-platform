import type { Schemas } from "@ecst/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Trash2 } from "lucide-react";
import { useState } from "react";

import { useConfirm } from "../../components/Confirm";
import { ALL } from "../../components/Pager";
import { WhenEmpty } from "../../components/WhenEmpty";
import { Button, Card, Chip, Notice, problemMessage, SectionLabel } from "../../components/ui";
import { api, everyPage } from "../../lib/api";
import { count, levelSemester, N } from "../../lib/format";
import { num } from "../../lib/reports";
import { nextSection, sectionsOf } from "../../lib/sections";

type Course = Schemas["Course"];
type Opened = { course: number; section: string };

/** How many rows show before «اعرض الباقي». */
const FIRST = 12;

/** The department's courses in use, whatever the term: the programmes' plans. */
export function usePlanCourses(department: number | undefined) {
  return useQuery({
    queryKey: ["courses", "plan", department],
    enabled: !!department,
    queryFn: async () =>
      everyPage((page) =>
        api.GET("/api/v1/courses", {
          params: { query: { ...ALL, page, department, is_active: true } as never },
        }),
      ),
  });
}

/** Opens one course in the term, as its next free section. */
export async function openCourse(course: number, term: number, offerings: Opened[]) {
  const { data, error } = await api.POST("/api/v1/offerings", {
    body: { course, term, section: nextSection(course, offerings) } as never,
  });
  if (!data) throw error;
  return data;
}

/**
 * Opens courses the plan already has in the current term (2026-12-25): until now the page could
 * only write a new course, so last year's courses and a second section could not be opened at
 * all. It starts on the term's own courses not open yet; «كل مواد الخطة» holds the rest, for a
 * second section or a course that is repeated.
 */
export function OpenFromPlan({
  department,
  term,
  termOrder,
  offerings,
  matches,
  canDelete,
  onDeleteWithEverything,
}: {
  department: number;
  term: number;
  termOrder: number;
  offerings: Opened[];
  /** The programme, level and semester chosen at the top of the page. */
  matches: (course: Course) => boolean;
  canDelete: boolean;
  /** The system admin's way: the course with all it holds. */
  onDeleteWithEverything?: (course: number) => void;
}) {
  const confirm = useConfirm();
  const client = useQueryClient();
  const courses = usePlanCourses(department);
  const [show, setShow] = useState<"due" | "all">("due");
  const [q, setQ] = useState("");
  const [picked, setPicked] = useState<number[]>([]);
  const [more, setMore] = useState(false);
  const [failed, setFailed] = useState<{ name: string; why: string }[]>([]);
  const [opened, setOpened] = useState(0);

  const inPlan = (courses.data ?? []).filter(matches);
  const due = inPlan.filter(
    (c) => (c.default_term_order ?? 1) === termOrder && !sectionsOf(c.id, offerings).length,
  );
  const needle = q.trim().toLowerCase();
  const rows = (show === "due" ? due : inPlan).filter(
    (c) => !needle || c.code.toLowerCase().includes(needle) || c.name_ar.includes(q.trim()),
  );
  const visible = more ? rows : rows.slice(0, FIRST);
  // Only what the list still holds is opened: a filter changed since may have hidden the rest.
  const chosen = rows.filter((c) => picked.includes(c.id));
  const allPicked = rows.length > 0 && chosen.length === rows.length;

  const open = useMutation({
    mutationFn: async () => {
      const refused: { name: string; why: string }[] = [];
      let done = 0;
      for (const course of chosen) {
        try {
          await openCourse(course.id, term, offerings);
          done += 1;
        } catch (error) {
          refused.push({ name: course.name_ar, why: problemMessage(error, "تعذّر الاتصال.") });
        }
      }
      return { refused, done };
    },
    onMutate: () => {
      setFailed([]);
      setOpened(0);
    },
    onSuccess: ({ refused, done }) => {
      setFailed(refused);
      setOpened(done);
      setPicked([]);
    },
    onSettled: () => client.invalidateQueries({ queryKey: ["offerings"] }),
  });
  const remove = useMutation({
    mutationFn: async (id: number) => {
      const { error, response } = await api.DELETE("/api/v1/courses/{id}", {
        params: { path: { id } },
      });
      if (!response.ok) throw error;
    },
    onSettled: () => client.invalidateQueries({ queryKey: ["courses"] }),
  });

  return (
    <section id="open-from-plan" className="mt-6">
      <SectionLabel>فتح مواد من الخطة</SectionLabel>
      <Card className="divide-y divide-border-soft">
        <div className="flex flex-wrap items-center gap-2 p-4">
          <Chip
            active={show === "due"}
            onClick={() => {
              setShow("due");
              setPicked([]);
            }}
          >
            مواد هذا الفصل غير المفتوحة {num(due.length)}
          </Chip>
          <Chip
            active={show === "all"}
            onClick={() => {
              setShow("all");
              setPicked([]);
            }}
          >
            كل مواد الخطة {num(inPlan.length)}
          </Chip>
          <input
            type="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="بحث برمز المادة أو اسمها"
            aria-label="بحث في مواد الخطة"
            className="min-h-10 w-full rounded-full border border-border-soft bg-surface px-4 text-sm sm:max-w-xs sm:flex-1"
          />
        </div>
        {rows.length > 0 && (
          <label className="flex min-h-11 items-center gap-3 bg-surface-alt px-4 text-sm font-semibold text-text">
            <input
              type="checkbox"
              checked={allPicked}
              disabled={open.isPending}
              onChange={() => setPicked(allPicked ? [] : rows.map((c) => c.id))}
              className="size-5"
            />
            تحديد الكل ({num(rows.length)})
          </label>
        )}
        {visible.map((c) => {
          const now = sectionsOf(c.id, offerings);
          return (
            <div key={c.id} className="flex items-center gap-2 pe-2" data-plan-course={c.code}>
              <label className="flex min-h-11 min-w-0 flex-1 items-center gap-3 py-2.5 ps-4 text-sm">
                <input
                  type="checkbox"
                  checked={picked.includes(c.id)}
                  disabled={open.isPending}
                  onChange={() =>
                    setPicked((ids) =>
                      ids.includes(c.id) ? ids.filter((id) => id !== c.id) : [...ids, c.id],
                    )
                  }
                  className="size-5 shrink-0"
                />
                <span className="min-w-0">
                  <span className="block font-bold text-text">
                    {c.name_ar} <bdi className="font-normal text-text-muted">{c.code}</bdi>
                  </span>
                  <span className="block text-xs text-text-muted">
                    {levelSemester(c.default_level, c.default_term_order)}
                    {now.length > 0 && (
                      <>
                        {" · "}مفتوحة: شعبة <bdi>{now.join("، ")}</bdi>. تُفتح الآن شعبة{" "}
                        <bdi>{nextSection(c.id, offerings)}</bdi>
                      </>
                    )}
                  </span>
                </span>
              </label>
              {canDelete && !now.length && (
                <button
                  type="button"
                  aria-label={`حذف ${c.name_ar} من الخطة`}
                  disabled={remove.isPending}
                  onClick={async () =>
                    onDeleteWithEverything
                      ? onDeleteWithEverything(c.id)
                      : (await confirm({
                          title: `حذف «${c.name_ar}» من خطة البرنامج؟`,
                          body: "لا تعود تظهر في الخطة. لا تُحذف مادة دُرّست في أي فصل — يرفضها النظام.",
                          confirm: "حذف من الخطة",
                        })) && remove.mutate(c.id)
                  }
                  className="grid size-11 shrink-0 place-items-center rounded-full text-text-muted hover:bg-surface-alt hover:text-danger-strong"
                >
                  <Trash2 size={15} aria-hidden />
                </button>
              )}
            </div>
          );
        })}
        {!rows.length && (
          <WhenEmpty of={courses}>
            <p className="px-4 py-5 text-sm text-text-muted">
              {needle
                ? "لا مادة بهذا الرمز أو الاسم."
                : !inPlan.length
                  ? "لا مواد في الخطة بعد. أضفها من «مادة جديدة هذا الفصل»."
                  : "كل مواد هذا الفصل مفتوحة. لفتح شعبة ثانية اختر «كل مواد الخطة»."}
            </p>
          </WhenEmpty>
        )}
        {(rows.length > visible.length || chosen.length > 0) && (
          <div className="flex flex-wrap items-center gap-2 p-4">
            {chosen.length > 0 && (
              <Button disabled={open.isPending} onClick={() => open.mutate()}>
                {open.isPending ? "لحظة…" : `فتح المحدد في هذا الفصل (${num(chosen.length)})`}
              </Button>
            )}
            {rows.length > visible.length && (
              <Button variant="secondary" onClick={() => setMore(true)}>
                اعرض الباقي ({num(rows.length - visible.length)})
              </Button>
            )}
          </div>
        )}
      </Card>
      <div className="mt-2 space-y-2">
        {opened > 0 && (
          <Notice tone="success">
            فُتحت {count(opened, N.course)}. عيّن لها أستاذًا من القائمة أعلاه.
          </Notice>
        )}
        {failed.map((f) => (
          <Notice key={f.name}>
            {f.name}: {f.why}
          </Notice>
        ))}
        {remove.isError && <Notice>{problemMessage(remove.error)}</Notice>}
      </div>
    </section>
  );
}
