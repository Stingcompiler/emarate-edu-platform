import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api, everyPage } from "../lib/api";
import { useCurrentTerm } from "../lib/department";
import { FormDialog } from "./FormDialog";
import { ALL } from "./Pager";
import { ChoiceField } from "./Select";
import { useToast } from "./Toast";
import { Card, Notice, problemMessage } from "./ui";

/**
 * Enrols one student in one course of the current term: a course to repeat, or a correction the
 * enrolment of a whole level does not make (docs/roles-matrix.md, `enrollment.manage`; the page
 * only read the list before 2026-12-25). The server has the last word on the student.
 */
export function EnrollDialog({
  student,
  enrolled,
  onClose,
}: {
  student: string;
  /** The courses the student is in now: left out of the list. */
  enrolled: number[];
  onClose: () => void;
}) {
  const client = useQueryClient();
  const toast = useToast();
  const term = useCurrentTerm();
  const [offering, setOffering] = useState("");
  const [missing, setMissing] = useState(false);
  const offerings = useQuery({
    queryKey: ["offerings", "open", term.data?.id],
    enabled: !!term.data,
    queryFn: async () =>
      everyPage((page) =>
        api.GET("/api/v1/offerings", {
          params: { query: { ...ALL, page, term: term.data!.id, status: "active" } },
        }),
      ),
  });
  const save = useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/v1/enrollments", {
        body: { offering: Number(offering), student_record: student },
      });
      if (!data) throw error;
    },
    onSuccess: () => {
      toast("سُجّل الطالب في المادة");
      void client.invalidateQueries({ queryKey: ["enrollments"] });
      void client.invalidateQueries({ queryKey: ["offerings"] });
      onClose();
    },
  });
  const noTerm = term.isSuccess && !term.data;
  const problem = save.error ?? term.error ?? offerings.error;
  return (
    <FormDialog
      title="تسجيل في مادة"
      submit={noTerm ? "حسنًا، فهمت" : save.isPending ? "جارٍ التسجيل…" : "تسجيل"}
      cancel={!noTerm}
      busy={save.isPending}
      onSubmit={() => (noTerm ? onClose() : offering ? save.mutate() : setMissing(true))}
      onClose={onClose}
    >
      <p className="text-sm leading-6 text-text-muted">
        {noTerm
          ? "لا يوجد فصل دراسي حالي. يحدده مدير النظام من الهيكل الأكاديمي."
          : `مواد ${term.data?.name_ar ?? "الفصل الحالي"} المفتوحة. تظهر المادة للطالب في «موادي» فورًا.`}
      </p>
      {!noTerm && (
        <Card>
          <ChoiceField
            label="المادة والشعبة"
            value={offering}
            options={(offerings.data ?? [])
              .filter((o) => !enrolled.includes(o.id))
              .map((o) => ({
                value: String(o.id),
                label: `${o.course_detail.code} · ${o.course_detail.name_ar} (${o.section})`,
              }))}
            loading={term.isPending || offerings.isPending}
            searchPlaceholder="ابحث بالرمز أو الاسم"
            empty="لا مواد متاحة"
            required
            error={missing ? "اختر المادة." : undefined}
            onChange={(v) => {
              setOffering(v);
              setMissing(false);
            }}
          />
        </Card>
      )}
      {problem && <Notice>{problemMessage(problem)}</Notice>}
    </FormDialog>
  );
}

/** Takes the student off a course: the enrolment stays in their record as withdrawn. */
export function useDropCourse() {
  const client = useQueryClient();
  const toast = useToast();
  return useMutation({
    mutationFn: async (id: number) => {
      const { data, error } = await api.POST("/api/v1/enrollments/{id}/drop", {
        params: { path: { id } },
      });
      if (!data) throw error;
    },
    onSuccess: () => {
      toast("سُحب الطالب من المادة");
      void client.invalidateQueries({ queryKey: ["enrollments"] });
      void client.invalidateQueries({ queryKey: ["offerings"] });
    },
  });
}
