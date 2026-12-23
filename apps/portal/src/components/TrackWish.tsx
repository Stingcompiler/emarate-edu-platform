import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api } from "../lib/api";
import type { Me } from "../lib/auth";
import { useToast } from "./Toast";
import { Button, Card, Chip, Notice, problemMessage } from "./ui";

/**
 * «اختر تخصصك» (owner, 2026-12-23): from the semester before the programme branches, the student
 * names the track they want; the programme or the department approves it. Gone once decided.
 */
export function TrackWish({ student }: { student: NonNullable<Me["student"]> }) {
  const client = useQueryClient();
  const toast = useToast();
  const wished = student.track_options.find((t) => t.id === student.track_wish);
  const [picked, setPicked] = useState<number | null>(null);
  const [changing, setChanging] = useState(false);
  const save = useMutation({
    mutationFn: async (track: number) => {
      const { error, response } = await api.PUT("/api/v1/me/track", { body: { track } });
      if (!response.ok) throw error;
    },
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["me"] });
      setChanging(false);
      toast("أُرسلت رغبتك");
    },
  });
  if (!student.track_options.length) return null;
  const choosing = !wished || changing;
  const value = picked ?? wished?.id ?? null;
  return (
    <Card className="mb-4 p-4">
      <section aria-labelledby="track-wish">
        <h2 id="track-wish" className="font-bold text-text">
          {wished ? `رغبتك: تخصص ${wished.name_ar}` : "اختر تخصصك"}
        </h2>
        <p className="mt-1 text-sm leading-relaxed text-text-muted">
          {wished
            ? "تنتظر اعتماد البرنامج أو القسم، ويصلك إشعار عند اعتمادها."
            : "يتوزع طلاب برنامجك على التخصصات. سجّل رغبتك، ويعتمدها البرنامج أو القسم."}
        </p>
        {choosing ? (
          <>
            <div role="group" aria-label="التخصصات" className="mt-3 flex flex-wrap gap-2">
              {student.track_options.map((t) => (
                <Chip key={t.id} active={value === t.id} onClick={() => setPicked(t.id)}>
                  {t.name_ar}
                </Chip>
              ))}
            </div>
            <div className="mt-3 flex flex-wrap gap-2">
              <Button
                className="min-h-11 px-5"
                disabled={value == null || save.isPending}
                why={value == null ? "اختر تخصصًا" : undefined}
                onClick={() => value != null && save.mutate(value)}
              >
                إرسال الرغبة
              </Button>
              {wished && (
                <Button
                  variant="secondary"
                  className="min-h-11 px-5"
                  onClick={() => {
                    setPicked(null);
                    setChanging(false);
                  }}
                >
                  إلغاء
                </Button>
              )}
            </div>
          </>
        ) : (
          <Button
            variant="secondary"
            className="mt-3 min-h-11 px-5"
            onClick={() => setChanging(true)}
          >
            تغيير الرغبة
          </Button>
        )}
        {save.isError && (
          <div className="mt-3">
            <Notice>{problemMessage(save.error)}</Notice>
          </div>
        )}
      </section>
    </Card>
  );
}
