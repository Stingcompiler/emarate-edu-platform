import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useCallback, useId, useRef, useState } from "react";

import { api } from "../lib/api";
import { type Me, useSignOut } from "../lib/auth";
import { planSemester } from "../lib/format";
import { SemesterPicker } from "./SemesterPicker";
import { Button, Notice, problemMessage } from "./ui";
import { useDialogFocus } from "./useDialogFocus";

/**
 * The signed-in student sets their own semester (owner, 2026-12-06).
 *
 * - ``first``: nobody chose it yet — the college's lists carry no levels — so the portal asks
 *   once and waits: no «later», because every list of the term depends on the answer.
 * - ``change``: the system admin lets students change it, once a term; the department hears.
 */
export function SemesterDialog({
  student,
  mode,
  onClose,
}: {
  student: NonNullable<Me["student"]>;
  mode: "first" | "change";
  onClose?: () => void;
}) {
  const panel = useRef<HTMLFormElement>(null);
  const title = useId();
  const client = useQueryClient();
  const signOut = useSignOut();
  const current = planSemester(student.level, student.semester);
  const [value, setValue] = useState<number | null>(mode === "change" ? current : null);
  const [missing, setMissing] = useState(false);
  // The first choice has no way out but to answer (or to sign out).
  const close = useCallback(() => onClose?.(), [onClose]);
  useDialogFocus(true, panel, close);
  const save = useMutation({
    mutationFn: async (semester: number) => {
      const { data, error } = await api.POST("/api/v1/me/semester", { body: { semester } });
      if (!data) throw error;
      return data;
    },
    onSuccess: async (me) => {
      client.setQueryData(["me"], me);
      // The term's courses followed the semester: every list is read again.
      await client.invalidateQueries();
      onClose?.();
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (save.isPending) return;
    if (value === null) return setMissing(true);
    if (mode === "change" && value === current) return onClose?.();
    save.mutate(value);
  };
  return (
    <div className="fixed inset-0 z-[70] flex items-end justify-center lg:items-center">
      <div
        aria-hidden="true"
        className="motion-backdrop absolute inset-0 bg-black/40"
        onClick={close}
      />
      <form
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-labelledby={title}
        noValidate
        onSubmit={submit}
        className="motion-sheet relative max-h-[90dvh] w-full max-w-md overflow-y-auto rounded-t-3xl bg-surface pb-[max(1.25rem,env(safe-area-inset-bottom))] pt-5 shadow-xl lg:rounded-2xl lg:pb-5"
      >
        <div className="px-5">
          <h2 id={title} className="text-lg font-bold text-text">
            {mode === "first" ? "اختر فصلك الدراسي" : "تبديل الفصل الدراسي"}
          </h2>
          <p className="mt-1 text-sm leading-relaxed text-text-muted">
            {mode === "first"
              ? "نحتاجه مرة واحدة لنعرض لك مواد فصلك واختباراته وجدوله."
              : "يُسمح بالتبديل مرة واحدة في الفصل الدراسي. موادك تتبع فصلك الجديد، وما عملت فيه من مواد يبقى لك، ويُبلَّغ قسمك بالتبديل."}
          </p>
        </div>
        {/* The picker carries its own side padding (it also sits inside the registration card). */}
        <div className="px-1">
          <SemesterPicker
            levels={student.levels_count}
            open={student.open_semesters}
            value={value}
            onChange={(n) => {
              setValue(n);
              setMissing(false);
            }}
            error={missing ? "اختر فصلك الدراسي." : undefined}
          />
        </div>
        <div className="space-y-3 px-5">
          {save.isError && <Notice>{problemMessage(save.error)}</Notice>}
          <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            {mode === "change" ? (
              <Button variant="secondary" className="min-h-11 px-5" onClick={close}>
                إلغاء
              </Button>
            ) : (
              <Button
                variant="secondary"
                className="min-h-11 px-5"
                onClick={async () => {
                  await signOut();
                  window.location.assign("/login");
                }}
              >
                تسجيل الخروج
              </Button>
            )}
            <Button type="submit" className="min-h-11 px-5" aria-busy={save.isPending}>
              {mode === "first" ? "حفظ فصلي" : "تبديل الفصل"}
            </Button>
          </div>
        </div>
      </form>
    </div>
  );
}
