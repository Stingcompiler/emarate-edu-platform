import type { Schemas } from "@ecst/api";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, Pencil, Plus, Trash2 } from "lucide-react";
import { useState } from "react";

import { api } from "../lib/api";
import { planSemesters } from "../lib/format";
import { useConfirm } from "./Confirm";
import { Select } from "./Select";
import { useToast } from "./Toast";
import { Button, Labeled, Notice, problemMessage } from "./ui";

type Program = Schemas["Program"];
const INPUT = "min-h-10 w-full min-w-0 rounded-md border border-border bg-surface px-3 text-sm";

/**
 * «التخصصات» of a programme (owner, 2026-12-23): the students study its first semesters
 * together, then each takes one of these. The semester they start from, then their names; each
 * change is saved at once.
 */
export function ProgramTracks({ program, deletes }: { program: Program; deletes: boolean }) {
  const client = useQueryClient();
  const confirm = useConfirm();
  const toast = useToast();
  const tracks = program.tracks ?? [];
  const [names, setNames] = useState({ ar: "", en: "" });
  const [editing, setEditing] = useState<{ id: number; ar: string; en: string } | null>(null);
  const done = async (said: string) => {
    toast(said);
    await client.invalidateQueries({ queryKey: ["programs"] });
  };
  const start = useMutation({
    mutationFn: async (n: number | null) => {
      const { data, error } = await api.PATCH("/api/v1/programs/{id}", {
        params: { path: { id: program.id } },
        body: { tracks_from_semester: n },
      });
      if (!data) throw error;
    },
    onSuccess: () => done("حُفظ بدء التخصص"),
  });
  const add = useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/v1/program-tracks", {
        body: { program: program.id, name_ar: names.ar.trim(), name_en: names.en.trim() },
      });
      if (!data) throw error;
    },
    onSuccess: () => {
      setNames({ ar: "", en: "" });
      return done("أُضيف التخصص");
    },
  });
  const rename = useMutation({
    mutationFn: async (t: { id: number; ar: string; en: string }) => {
      const { data, error } = await api.PATCH("/api/v1/program-tracks/{id}", {
        params: { path: { id: t.id } },
        body: { name_ar: t.ar.trim(), name_en: t.en.trim() },
      });
      if (!data) throw error;
    },
    onSuccess: () => {
      setEditing(null);
      return done("حُفظ التخصص");
    },
  });
  const remove = useMutation({
    mutationFn: async (id: number) => {
      const { error, response } = await api.DELETE("/api/v1/program-tracks/{id}", {
        params: { path: { id } },
      });
      if (!response.ok) throw error;
    },
    onSuccess: () => done("حُذف التخصص"),
  });
  const all = [start, add, rename, remove];
  const failed = all.find((m) => m.isError)?.error;
  const fresh = () => all.forEach((m) => m.reset());
  return (
    <section
      aria-labelledby={`tracks-${program.id}`}
      className="space-y-3 border-t border-border-soft p-4"
    >
      <div>
        <h3 id={`tracks-${program.id}`} className="text-sm font-semibold">
          التخصصات داخل البرنامج
        </h3>
        <p className="mt-1 text-xs leading-relaxed text-text-muted">
          يدرس طلاب البرنامج معًا، ثم يتوزعون على التخصصات من الفصل الذي تحدده. اترك الخيار على «لا
          تخصصات» إن كان البرنامج مسارًا واحدًا.
        </p>
      </div>
      <Labeled label="يبدأ التخصص من" className="@lg:max-w-md">
        <Select
          value={program.tracks_from_semester ?? ""}
          disabled={start.isPending}
          onChange={(e) => {
            fresh();
            start.mutate(e.target.value ? Number(e.target.value) : null);
          }}
          className={INPUT}
        >
          <option value="">لا تخصصات</option>
          {planSemesters(program.levels_count)
            .slice(1)
            .map((s) => (
              <option key={s.n} value={s.n}>
                {s.label}
              </option>
            ))}
        </Select>
      </Labeled>
      {program.tracks_from_semester != null && (
        <>
          {tracks.length > 0 && (
            <ul className="divide-y divide-border-soft rounded-lg bg-surface-alt">
              {tracks.map((t) =>
                editing?.id === t.id ? (
                  <li key={t.id} className="grid gap-2 p-3 @lg:grid-cols-[1fr_1fr_auto]">
                    <input
                      autoFocus
                      aria-label="اسم التخصص"
                      value={editing.ar}
                      onChange={(e) => setEditing({ ...editing, ar: e.target.value })}
                      className={INPUT}
                    />
                    <input
                      dir="ltr"
                      aria-label="اسم التخصص بالإنجليزية"
                      placeholder="English name"
                      value={editing.en}
                      onChange={(e) => setEditing({ ...editing, en: e.target.value })}
                      className={INPUT}
                    />
                    <span className="flex gap-2">
                      <Button
                        className="min-h-10 px-3"
                        disabled={!editing.ar.trim() || rename.isPending}
                        why={editing.ar.trim() ? undefined : "اكتب الاسم"}
                        onClick={() => {
                          fresh();
                          rename.mutate(editing);
                        }}
                      >
                        <Check size={16} aria-hidden />
                        حفظ
                      </Button>
                      <Button
                        variant="secondary"
                        className="min-h-10 px-3"
                        onClick={() => setEditing(null)}
                      >
                        إلغاء
                      </Button>
                    </span>
                  </li>
                ) : (
                  <li key={t.id} className="flex items-center gap-1 px-3 py-1.5 text-sm">
                    <span className="flex min-w-0 flex-1 flex-wrap items-baseline gap-x-2">
                      <b className="font-semibold">{t.name_ar}</b>
                      {t.name_en && <bdi className="text-xs text-text-muted">{t.name_en}</bdi>}
                    </span>
                    <button
                      type="button"
                      aria-label={`تعديل تخصص ${t.name_ar}`}
                      onClick={() => {
                        fresh();
                        setEditing({ id: t.id, ar: t.name_ar, en: t.name_en ?? "" });
                      }}
                      className="grid size-11 place-items-center rounded-full text-text-muted hover:bg-surface hover:text-primary lg:size-9"
                    >
                      <Pencil size={15} aria-hidden />
                    </button>
                    {deletes && (
                      <button
                        type="button"
                        aria-label={`حذف تخصص ${t.name_ar}`}
                        onClick={async () => {
                          fresh();
                          if (
                            await confirm({
                              title: `حذف تخصص «${t.name_ar}»؟`,
                              body: "يُحذف ما دام لا مواد فيه ولا طلاب.",
                              confirm: "حذف التخصص",
                            })
                          )
                            remove.mutate(t.id);
                        }}
                        className="grid size-11 place-items-center rounded-full text-text-muted hover:bg-surface hover:text-danger-strong lg:size-9"
                      >
                        <Trash2 size={15} aria-hidden />
                      </button>
                    )}
                  </li>
                ),
              )}
            </ul>
          )}
          <form
            className="grid gap-2 @lg:grid-cols-[1fr_1fr_auto] @lg:items-end"
            onSubmit={(e) => {
              e.preventDefault();
              if (!names.ar.trim() || add.isPending) return;
              fresh();
              add.mutate();
            }}
          >
            <Labeled label="تخصص جديد">
              <input
                value={names.ar}
                onChange={(e) => setNames({ ...names, ar: e.target.value })}
                placeholder="محاسبة"
                className={INPUT}
              />
            </Labeled>
            <Labeled label="بالإنجليزية (اختياري)">
              <input
                dir="ltr"
                value={names.en}
                onChange={(e) => setNames({ ...names, en: e.target.value })}
                placeholder="Accounting"
                className={INPUT}
              />
            </Labeled>
            <Button
              type="submit"
              variant="secondary"
              className="min-h-10 px-3"
              disabled={!names.ar.trim() || add.isPending}
              why={names.ar.trim() ? undefined : "اكتب اسم التخصص"}
            >
              <Plus size={16} aria-hidden />
              إضافة التخصص
            </Button>
          </form>
        </>
      )}
      {failed ? <Notice>{problemMessage(failed)}</Notice> : null}
    </section>
  );
}
