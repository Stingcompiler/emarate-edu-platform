import type { Schemas } from "@ecst/api";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api, everyPage } from "../lib/api";
import { latinDigits } from "../lib/digits";
import { fromPlanSemester, planSemester, planSemesters } from "../lib/format";
import { FormDialog } from "./FormDialog";
import { ALL } from "./Pager";
import { useToast } from "./Toast";
import { branches, TrackPick } from "./TrackPick";
import { Card, Field, Notice, problemMessage, SelectField } from "./ui";

type Fields = "code" | "name_ar" | "credit_hours" | "program" | "section";

/** The first message of a field in a refusal of the server, to show under that field. */
const refusal = (error: unknown, field: string) =>
  (error as { errors?: Record<string, string[]> } | null)?.errors?.[field]?.[0];

/**
 * Corrects a course's details and this section's letter (courses.manage, owner 2026-09-29). It
 * was a row squeezed under the course: on large screens its fields lay over each other and the
 * section was pushed off the page (owner, 2026-12-25).
 */
export function EditCourse({
  offering,
  sections,
  department,
  onClose,
}: {
  offering: { id: number; section: string; course_detail: Schemas["CourseSummary"] };
  /** The course's other sections this term: two cannot share a letter. */
  sections: string[];
  department: number;
  onClose: () => void;
}) {
  const c = offering.course_detail;
  const client = useQueryClient();
  const toast = useToast();
  // A course from before programmes owned them is given its programme here (owner,
  // 2026-11-13); one that has a programme keeps it.
  const programs = useQuery({
    queryKey: ["programs", department],
    queryFn: async () =>
      everyPage((page) =>
        api.GET("/api/v1/programs", { params: { query: { ...ALL, page, department } as never } }),
      ),
  });
  const [f, setF] = useState({
    code: c.code,
    name_ar: c.name_ar,
    name_en: c.name_en ?? "",
    credit_hours: String(c.credit_hours ?? 3),
    semester: planSemester(c.default_level, c.default_term_order),
    program: c.program == null ? "" : String(c.program),
    section: offering.section,
    tracks: c.tracks.map((t) => t.id),
  });
  const set = (change: Partial<typeof f>) => {
    setF({ ...f, ...change });
    save.reset();
  };
  const [checked, setChecked] = useState(false);
  const mine = programs.data?.find((p) => String(p.id) === f.program);
  const branched = branches(mine, f.semester);
  const hours = Number(f.credit_hours);
  const section = f.section.trim();
  const wrong: Partial<Record<Fields, string>> = {
    ...(!f.code.trim() && { code: "اكتب رمز المادة." }),
    ...(!f.name_ar.trim() && { name_ar: "اكتب اسم المادة." }),
    ...(!(Number.isInteger(hours) && hours >= 1 && hours <= 12) && {
      credit_hours: "الساعات من 1 إلى 12.",
    }),
    ...(!section && { section: "اكتب الشعبة." }),
    ...(section !== offering.section &&
      sections.includes(section) && { section: `الشعبة ${section} موجودة لهذه المادة.` }),
  };
  const save = useMutation({
    mutationFn: async () => {
      const at = fromPlanSemester(f.semester);
      const course = await api.PATCH("/api/v1/courses/{id}", {
        params: { path: { id: c.id } },
        body: {
          code: f.code.trim().toUpperCase(),
          name_ar: f.name_ar.trim(),
          name_en: f.name_en.trim(),
          credit_hours: hours,
          default_level: at.level,
          default_term_order: at.semester,
          ...(c.program == null && f.program ? { program: Number(f.program) } : {}),
          // Moved before the tracks start, it is for every student again.
          ...(mine ? { tracks: branched ? f.tracks : [] } : {}),
        },
      });
      if (!course.data) throw course.error;
      if (section !== offering.section) {
        const moved = await api.PATCH("/api/v1/offerings/{id}", {
          params: { path: { id: offering.id } },
          body: { section },
        });
        if (!moved.data) throw moved.error;
      }
    },
    onSuccess: () => {
      toast("حُفظت المادة");
      onClose();
    },
    // Refused at the section, the course's own details are saved already: read them again.
    onSettled: () => {
      void client.invalidateQueries({ queryKey: ["offerings"] });
      void client.invalidateQueries({ queryKey: ["courses"] });
    },
  });
  const errorOf = (field: Fields) =>
    (checked ? wrong[field] : undefined) ?? refusal(save.error, field);
  const shown = (["code", "name_ar", "credit_hours", "section"] as const).some((x) =>
    refusal(save.error, x),
  );
  // Never fewer than the course's own semester, or the list would show another one.
  const levels = Math.max(mine?.levels_count ?? 5, Math.ceil(f.semester / 2));
  return (
    <FormDialog
      title="تعديل المادة"
      submit={save.isPending ? "جارٍ الحفظ…" : "حفظ"}
      busy={save.isPending}
      onSubmit={() => (Object.keys(wrong).length ? setChecked(true) : save.mutate())}
      onClose={onClose}
    >
      <Card className="overflow-hidden">
        <Field
          label="اسم المادة"
          requiredMark
          maxLength={200}
          value={f.name_ar}
          error={errorOf("name_ar")}
          onChange={(e) => set({ name_ar: e.target.value })}
        />
        <Field
          label="الاسم بالإنجليزية (اختياري)"
          dir="ltr"
          maxLength={200}
          value={f.name_en}
          onChange={(e) => set({ name_en: e.target.value })}
        />
        <div className="grid grid-cols-2 border-b border-border-soft [&>label]:border-b-0">
          <Field
            label="رمز المادة"
            requiredMark
            dir="ltr"
            maxLength={20}
            value={f.code}
            error={errorOf("code")}
            onChange={(e) => set({ code: e.target.value })}
          />
          <Field
            label="الساعات المعتمدة"
            requiredMark
            inputMode="numeric"
            maxLength={2}
            value={f.credit_hours}
            error={errorOf("credit_hours")}
            onChange={(e) => set({ credit_hours: latinDigits(e.target.value) })}
          />
        </div>
        {c.program == null && (
          <SelectField
            label="البرنامج"
            value={f.program}
            onChange={(e) => set({ program: e.target.value, tracks: [] })}
          >
            <option value="">اختر البرنامج…</option>
            {(programs.data ?? []).map((p) => (
              <option key={p.id} value={p.id}>
                {p.name_ar}
              </option>
            ))}
          </SelectField>
        )}
        <SelectField
          label="الفصل في الخطة"
          value={f.semester}
          onChange={(e) => set({ semester: Number(e.target.value) })}
        >
          {planSemesters(levels).map((x) => (
            <option key={x.n} value={x.n}>
              {x.label}
            </option>
          ))}
        </SelectField>
        <Field
          label="الشعبة"
          requiredMark
          dir="ltr"
          maxLength={10}
          value={f.section}
          error={errorOf("section")}
          hint="اسم هذه الشعبة وحدها. بقية البيانات للمادة بكل شعبها."
          onChange={(e) => set({ section: e.target.value })}
        />
      </Card>
      {mine && branched && (
        <TrackPick program={mine} value={f.tracks} onChange={(tracks) => set({ tracks })} />
      )}
      {programs.isError && <Notice>{problemMessage(programs.error)}</Notice>}
      {save.isError && !shown && <Notice>{problemMessage(save.error)}</Notice>}
    </FormDialog>
  );
}
