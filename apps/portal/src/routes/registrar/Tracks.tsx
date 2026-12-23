import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Split } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";

import { useConfirm } from "../../components/Confirm";
import { ALL, Pager, useServerPages } from "../../components/Pager";
import { PortalShell } from "../../components/PortalShell";
import { useToast } from "../../components/Toast";
import {
  Button,
  Card,
  Chip,
  EmptyState,
  FilterBar,
  Notice,
  problemMessage,
} from "../../components/ui";
import { api, everyPage, ok } from "../../lib/api";
import { count, N, semesterName } from "../../lib/format";
import { hasRole, useMe } from "../../lib/auth";
import { num, Picker } from "../../lib/reports";
import { useKept, useKeptNumber, useKeptText } from "../../lib/kept";

/**
 * «اختيار التخصص» (owner, 2026-12-23): the students whose programme branches and who have no
 * track yet, with what they asked for and their GPA; whoever manages them decides, one or many
 * at once. «مُعتمد» lists those decided, to change one. A programme is chosen first: a decision
 * is one of its tracks.
 */
export function Tracks() {
  const me = useMe();
  const client = useQueryClient();
  const confirm = useConfirm();
  const toast = useToast();
  const [state, setState] = useKept("state", "waiting", ["waiting", "chosen"]);
  const [asked, setProgram] = useKeptNumber("program");
  const [search, setSearch] = useKeptText();
  const [picked, setPicked] = useState<Map<string, number | null>>(new Map());
  const programs = useQuery({
    queryKey: ["programs", "all"],
    queryFn: async () =>
      everyPage((page) => api.GET("/api/v1/programs", { params: { query: { ...ALL, page } } })),
  });
  const branching = (programs.data ?? []).filter((p) => p.tracks.length > 0);
  const program = branching.find((p) => p.id === asked) ?? branching[0];
  const list = useServerPages(
    ["track-choices", program?.id, state, search],
    async (page) =>
      ok(
        await api.GET("/api/v1/track-choices", {
          params: { query: { program: program!.id, state, search: search || undefined, page } },
        }),
      ),
    { enabled: !!program },
  );
  const clear = () => setPicked(new Map());
  const toggle = (id: string, wish: number | null) =>
    setPicked((now) => {
      const next = new Map(now);
      if (next.has(id)) next.delete(id);
      else next.set(id, wish);
      return next;
    });
  const decide = useMutation({
    mutationFn: async (groups: Map<number, string[]>) => {
      let changed = 0;
      for (const [track, students] of groups) {
        const { data, error } = await api.POST("/api/v1/track-choices", {
          body: { students, track },
        });
        if (!data) throw error;
        changed += data.changed;
      }
      return changed;
    },
    onSuccess: async (changed) => {
      clear();
      toast(`حُدِّد تخصص ${count(changed, N.student)}`);
    },
    // One track's group may be saved before another is refused: the list is read again either way.
    onSettled: () => {
      void client.invalidateQueries({ queryKey: ["track-choices"] });
      void client.invalidateQueries({ queryKey: ["students"] });
      void client.invalidateQueries({ queryKey: ["student"] });
    },
  });
  const put = async (track: { id: number; name_ar: string }) => {
    const ids = [...picked.keys()];
    if (
      await confirm({
        title: `وضع ${count(ids.length, N.student)} في تخصص «${track.name_ar}»؟`,
        body:
          state === "waiting"
            ? "يُسجَّلون في مواد التخصص لهذا الفصل، ويصل كلًّا منهم إشعار."
            : "تتبدل مواد التخصص لهذا الفصل، وتبقى نتائجهم السابقة وما عملوا فيه. يصل كلًّا منهم إشعار.",
        confirm: "اعتماد",
        tone: "primary",
      })
    )
      decide.mutate(new Map([[track.id, ids]]));
  };
  // Everyone picked asked for a track: one press gives each their own.
  const wishes = [...picked.values()];
  const asWished = state === "waiting" && wishes.every((w) => w != null);
  const approve = async () => {
    const groups = new Map<number, string[]>();
    for (const [id, wish] of picked) groups.set(wish!, [...(groups.get(wish!) ?? []), id]);
    const said = [...groups]
      .map(
        ([track, ids]) =>
          `${program?.tracks.find((t) => t.id === track)?.name_ar}: ${count(ids.length, N.student)}`,
      )
      .join("، ");
    if (
      await confirm({
        title: `اعتماد رغبات ${count(picked.size, N.student)}؟`,
        body: `${said}. يُسجَّلون في مواد تخصصهم لهذا الفصل، ويصل كلًّا منهم إشعار.`,
        confirm: "اعتماد",
        tone: "primary",
      })
    )
      decide.mutate(groups);
  };
  const rows = list.items;
  const allShown = rows.length > 0 && rows.every((r) => picked.has(r.public_id));
  const department = hasRole(
    me.data,
    "department_manager",
    "department_supervisor",
    "program_manager",
    "program_supervisor",
  );
  return (
    <PortalShell
      title="اختيار التخصص"
      subtitle={
        program?.tracks_from_semester
          ? `${program.name_ar} · من ${semesterName(program.tracks_from_semester)}`
          : undefined
      }
      back={
        department
          ? { label: "الطلاب", to: "/department/students" }
          : { label: "سجل الطلاب", to: "/students" }
      }
    >
      {programs.isError && <Notice>{problemMessage(programs.error)}</Notice>}
      {programs.isSuccess && !program ? (
        <Card>
          <EmptyState icon={<Split size={24} aria-hidden />} title="لا برامج فيها تخصصات">
            يضيفها مدير النظام من «الهيكل الأكاديمي»، داخل تعديل البرنامج.
          </EmptyState>
        </Card>
      ) : (
        <>
          <FilterBar>
            <div className="flex flex-wrap items-center gap-2">
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="بحث بالاسم أو رقم النظام"
                aria-label="بحث بالاسم أو رقم النظام"
                className="min-h-10 min-w-0 flex-1 rounded-md border border-border bg-surface px-4 text-sm sm:max-w-sm"
              />
              {branching.length > 1 && (
                <Picker
                  label="البرنامج"
                  value={program?.id}
                  items={branching}
                  name={(p) => p.name_ar}
                  onChange={(v) => {
                    setProgram(v);
                    clear();
                  }}
                />
              )}
            </div>
            <div className="mt-2 flex flex-wrap gap-2">
              {(
                [
                  ["waiting", "بانتظار التخصص"],
                  ["chosen", "حُدِّد تخصصهم"],
                ] as const
              ).map(([key, label]) => (
                <Chip
                  key={key}
                  active={state === key}
                  onClick={() => {
                    setState(key);
                    clear();
                  }}
                >
                  {label}
                  {state === key && list.query.isSuccess ? ` · ${num(list.count)}` : ""}
                </Chip>
              ))}
            </div>
          </FilterBar>
          {(list.query.isError || decide.isError) && (
            <div className="mt-4">
              <Notice>{problemMessage(decide.error ?? list.query.error)}</Notice>
            </div>
          )}
          {!rows.length && list.query.isSuccess ? (
            <Card className="mt-4">
              <EmptyState
                icon={<Split size={24} aria-hidden />}
                title={
                  search ? "لا نتائج" : state === "waiting" ? "لا أحد بالانتظار" : "لا أحد بعد"
                }
              >
                {search
                  ? "جرّب اسمًا أو رقمًا آخر."
                  : state === "waiting"
                    ? "يظهر الطالب هنا من الفصل الذي يسبق بدء التخصص."
                    : "يظهر هنا من اعتُمد تخصصه."}
              </EmptyState>
            </Card>
          ) : (
            <Card className="mt-4 divide-y divide-border-soft">
              {rows.length > 1 && (
                <label className="flex min-h-11 items-center gap-3 px-4 py-2 text-xs text-text-muted">
                  <input
                    type="checkbox"
                    className="size-5 accent-primary"
                    checked={allShown}
                    onChange={() =>
                      setPicked((now) => {
                        const next = new Map(now);
                        for (const r of rows)
                          if (allShown) next.delete(r.public_id);
                          else next.set(r.public_id, r.track_wish);
                        return next;
                      })
                    }
                  />
                  تحديد كل من في هذه الصفحة
                </label>
              )}
              {rows.map((r) => (
                <div key={r.public_id} className="flex items-center gap-3 px-4 py-2.5">
                  <input
                    type="checkbox"
                    className="size-5 shrink-0 accent-primary"
                    aria-label={`تحديد ${r.full_name_ar}`}
                    checked={picked.has(r.public_id)}
                    onChange={() => toggle(r.public_id, r.track_wish)}
                  />
                  <span className="min-w-0 flex-1 text-sm">
                    <Link
                      to={`/students/${r.public_id}`}
                      className="tap-44 block truncate font-semibold text-text hover:text-primary"
                    >
                      {r.full_name_ar}
                    </Link>
                    <span className="text-xs text-text-muted">
                      <bdi className="num">{r.university_number}</bdi> ·{" "}
                      {semesterName(r.plan_semester)} · المعدل{" "}
                      <bdi className="num">{r.gpa ?? "—"}</bdi>
                    </span>
                  </span>
                  <span className="shrink-0 text-end text-xs">
                    {state === "chosen" ? (
                      <b className="font-semibold text-text">{r.track_name}</b>
                    ) : r.wish_name ? (
                      <>
                        <span className="block text-text-muted">رغبته</span>
                        <b className="font-semibold text-text">{r.wish_name}</b>
                      </>
                    ) : (
                      <span className="text-text-muted">لم يسجّل رغبة</span>
                    )}
                  </span>
                </div>
              ))}
            </Card>
          )}
          <Pager page={list.page} count={list.count} onPage={list.setPage} />
          {picked.size > 0 && program && (
            <div className="sticky bottom-20 z-10 mt-4 lg:bottom-4">
              <Card className="flex flex-wrap items-center gap-2 p-3 shadow-lg">
                <p className="me-auto w-full text-sm text-text sm:w-auto">
                  المحدَّدون: <b>{count(picked.size, N.student)}</b>
                  {asWished ? "" : ". ضعهم في تخصص:"}
                </p>
                {asWished && (
                  <Button
                    className="min-h-11 px-4"
                    disabled={decide.isPending}
                    onClick={() => void approve()}
                  >
                    اعتماد رغباتهم
                  </Button>
                )}
                {program.tracks.map((t) => (
                  <Button
                    key={t.id}
                    variant={asWished ? "secondary" : "primary"}
                    aria-label={`وضع المحدَّدين في تخصص ${t.name_ar}`}
                    className="min-h-11 px-4"
                    disabled={decide.isPending}
                    onClick={() => void put(t)}
                  >
                    {t.name_ar}
                  </Button>
                ))}
                <Button variant="ghost" className="min-h-11 px-3" onClick={clear}>
                  إلغاء التحديد
                </Button>
              </Card>
            </div>
          )}
        </>
      )}
    </PortalShell>
  );
}
