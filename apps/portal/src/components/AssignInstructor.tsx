import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api, ok } from "../lib/api";
import { matches } from "../lib/search";
import { FormDialog } from "./FormDialog";
import { useToast } from "./Toast";
import { Notice, problemMessage } from "./ui";

type Role = "teacher" | "ta";

const WORDS = {
  teacher: {
    title: "تعيين أستاذ",
    own: "أساتذة البرنامج",
    none: "لا يوجد في المنصة من يحمل دور «أستاذ» ويمكن تعيينه.",
    done: "عُيّن الأستاذ",
  },
  ta: {
    title: "تعيين معيد",
    own: "معيدو البرنامج",
    none: "لا يوجد في المنصة من يحمل دور «معيد» ويمكن تعيينه.",
    done: "عُيّن المعيد",
  },
};

/**
 * Puts a teacher or a TA on a course: the programme's staff first, then everyone else who holds
 * the role, who joins the programme with the assignment. Before 2026-12-25 only the programme's
 * staff were offered, so a new programme's list was empty and did not say why.
 */
export function AssignInstructor({
  offering,
  role,
  onClose,
}: {
  offering: {
    id: number;
    section: string;
    course_detail: { name_ar: string; program?: number | null; program_name?: string | null };
  };
  role: Role;
  onClose: () => void;
}) {
  const words = WORDS[role];
  const client = useQueryClient();
  const toast = useToast();
  const [q, setQ] = useState("");
  const [user, setUser] = useState("");
  const [missing, setMissing] = useState(false);
  const people = useQuery({
    queryKey: ["candidates", offering.id, role],
    // Roles are granted on another page, often just before coming back here.
    staleTime: 0,
    queryFn: async () =>
      ok(
        await api.GET("/api/v1/offerings/{id}/candidates", {
          params: { path: { id: offering.id }, query: { role } },
        }),
      ) ?? [],
  });
  const all = people.data ?? [];
  const chosen = all.find((p) => p.public_id === user);
  const save = useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/v1/offerings/{id}/instructors", {
        params: { path: { id: offering.id } },
        body: { user, role, join: !chosen?.member },
      });
      if (!data) throw error;
    },
    onSuccess: () => {
      toast(words.done);
      for (const key of ["offerings", "members", "candidates"])
        void client.invalidateQueries({ queryKey: [key] });
      onClose();
    },
  });
  const nobody = people.isSuccess && !all.length;
  const shown = all.filter((p) => matches(q, p.full_name_ar, p.full_name_en, p.email));
  const groups = [
    { title: words.own, rows: shown.filter((p) => p.member) },
    { title: "من خارج البرنامج", rows: shown.filter((p) => !p.member) },
  ].filter((g) => g.rows.length);
  const problem = save.error ?? people.error;
  return (
    <FormDialog
      title={words.title}
      submit={nobody ? "حسنًا، فهمت" : save.isPending ? "جارٍ التعيين…" : "تعيين"}
      cancel={!nobody}
      busy={save.isPending}
      onSubmit={() => (nobody ? onClose() : chosen ? save.mutate() : setMissing(true))}
      onClose={onClose}
    >
      <p className="text-sm leading-6 text-text-muted">
        {offering.course_detail.name_ar} · شعبة <bdi>{offering.section}</bdi>
      </p>
      {people.isPending && <p className="text-sm text-text-muted">جارٍ التحميل…</p>}
      {nobody && (
        <p className="text-sm leading-6 text-text">
          {words.none} يمنح الدورَ مديرُ النظام أو أمين الشؤون العلمية من «المستخدمون»، ثم يظهر
          صاحبه هنا.
        </p>
      )}
      {all.length > 6 && (
        <input
          type="search"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="ابحث بالاسم أو البريد"
          aria-label="ابحث بالاسم أو البريد"
          className="block min-h-11 w-full rounded-md border border-border bg-surface px-3 text-base lg:text-sm"
        />
      )}
      {all.length > 0 && (
        <div className="max-h-[42dvh] overflow-y-auto rounded-md border border-border-soft">
          {groups.map((g) => (
            <fieldset key={g.title}>
              <legend className="w-full bg-surface-alt px-3 py-1.5 text-xs font-semibold text-text-muted">
                {g.title}
              </legend>
              {g.rows.map((p) => (
                <label
                  key={p.public_id}
                  className="flex min-h-12 cursor-pointer items-center gap-3 px-3 py-2 hover:bg-surface-alt has-checked:bg-primary-soft/60"
                >
                  <input
                    type="radio"
                    name="instructor"
                    value={p.public_id}
                    checked={p.public_id === user}
                    onChange={() => {
                      setUser(p.public_id);
                      setMissing(false);
                      save.reset();
                    }}
                    className="size-4 shrink-0 accent-primary"
                  />
                  <span className="min-w-0">
                    <span className="block text-sm text-text">{p.full_name_ar}</span>
                    <bdi className="block truncate text-xs text-text-muted">{p.email}</bdi>
                  </span>
                </label>
              ))}
            </fieldset>
          ))}
          {!shown.length && (
            <p className="px-3 py-5 text-center text-sm text-text-muted">لا أحد بهذا الاسم.</p>
          )}
        </div>
      )}
      {chosen && !chosen.member && offering.course_detail.program != null && (
        <p className="text-sm leading-6 text-text-muted">
          التعيين يضيف {chosen.full_name_ar} إلى «{offering.course_detail.program_name}» أيضًا.
        </p>
      )}
      {missing && !chosen && <Notice>اختر من القائمة أولًا.</Notice>}
      {problem && <Notice>{problemMessage(problem)}</Notice>}
    </FormDialog>
  );
}
