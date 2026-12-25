import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { useLocation } from "react-router";

import { useConfirm } from "../../components/Confirm";
import { useToast } from "../../components/Toast";
import { Button, Card, Notice, SectionLabel, problemMessage } from "../../components/ui";
import { api, ok } from "../../lib/api";
import { count, N, when } from "../../lib/format";

/** Messages that gave up after every retry (review 2026-12-24, P4): to whom, why, and one
 *  button to send them again. The admin's notice opens the page here (#mail). */
export function FailedMail() {
  const client = useQueryClient();
  const confirm = useConfirm();
  const toast = useToast();
  const { hash } = useLocation();
  const section = useRef<HTMLElement>(null);
  const failed = useQuery({
    queryKey: ["failed-emails"],
    queryFn: async () => ok(await api.GET("/api/v1/failed-emails")) ?? null,
  });
  const settle = useMutation({
    mutationFn: async (action: "resend" | "dismiss") => {
      const { data, error } = await api.POST("/api/v1/failed-emails", { body: { action } });
      if (!data) throw error;
      return { ...data, action };
    },
    onSuccess: ({ resent, dropped, action }) => {
      toast(
        action === "dismiss"
          ? "أُفرغت القائمة"
          : [
              resent
                ? `أُعيدت إلى الإرسال: ${count(resent, N.message)}`
                : "لا رسالة تصلح لإعادة الإرسال",
              dropped ? `وأُزيل ما انتهت فائدته (${dropped.toLocaleString("ar-u-nu-latn")})` : "",
            ]
              .filter(Boolean)
              .join("، "),
      );
      void client.invalidateQueries({ queryKey: ["failed-emails"] });
      void client.invalidateQueries({ queryKey: ["system-status"] });
    },
  });
  const total = failed.data?.count;
  const late = failed.data?.late ?? 0;
  useEffect(() => {
    if (hash === "#mail" && total != null) section.current?.scrollIntoView({ block: "center" });
  }, [hash, total]);
  return (
    <section id="mail" ref={section} aria-labelledby="mail-title" className="space-y-2">
      <SectionLabel>
        <span id="mail-title">البريد</span>
      </SectionLabel>
      {late > 0 && (
        <Card className="px-4 py-3 text-sm">
          <p className="font-semibold text-danger-strong">
            البريد متوقف، وتنتظر: {count(late, N.message)}
          </p>
          <p className="mt-0.5 text-xs leading-5 text-text-muted">
            {failed.data?.late_since && <>أقدمها {when(failed.data.late_since)}. </>}
            لم تخرج أي رسالة منذ عشر دقائق أو أكثر، فخدمة الإرسال على الخادم متوقفة غالبًا. اطلب من
            المسؤول عن الخادم إعادة تشغيلها، وستخرج الرسائل وحدها بعدها.
          </p>
        </Card>
      )}
      <Card className="text-sm">
        {failed.isError ? (
          <div className="p-4">
            <Notice>{problemMessage(failed.error, "تعذّر تحميل حالة البريد.")}</Notice>
          </div>
        ) : !total ? (
          <p className="px-4 py-3 text-text-muted">
            {failed.isPending
              ? "جارٍ التحميل…"
              : "لا رسائل متعثرة: كل ما أُرسل وصل إلى مزوّد البريد."}
          </p>
        ) : (
          <>
            <div className="px-4 py-3">
              <p className="font-semibold text-danger-strong">
                لم تصل إلى أصحابها: {count(total, N.message)}
              </p>
              <p className="mt-0.5 text-xs leading-5 text-text-muted">
                توقفت المنصة عن المحاولة بعد خمس مرات. إن فشلت كلها فالخلل من مزوّد البريد؛ وإن فشل
                عنوان واحد فهو غالبًا مكتوب خطأ.
              </p>
            </div>
            <ul className="max-h-72 divide-y divide-border-soft overflow-y-auto border-y border-border-soft">
              {failed.data!.latest.map((m) => (
                <li key={m.id} className="px-4 py-2.5">
                  <span className="flex flex-wrap justify-between gap-x-3">
                    <bdi dir="ltr" className="min-w-0 break-all font-semibold text-text">
                      {m.to}
                    </bdi>
                    <span className="text-xs text-text-muted">{when(m.created_at)}</span>
                  </span>
                  {m.error && (
                    <bdi dir="auto" className="block break-words text-xs text-text-muted">
                      {m.error}
                    </bdi>
                  )}
                </li>
              ))}
            </ul>
            {settle.isError && (
              <div className="px-4 pt-3">
                <Notice>{problemMessage(settle.error)}</Notice>
              </div>
            )}
            <div className="flex flex-wrap items-center gap-2 px-4 py-3">
              <Button onClick={() => settle.mutate("resend")} disabled={settle.isPending}>
                {settle.isPending ? "لحظة…" : "أعد الإرسال"}
              </Button>
              <Button
                variant="secondary"
                disabled={settle.isPending}
                onClick={async () =>
                  (await confirm({
                    title: "إفراغ القائمة دون إرسال؟",
                    body: "لن تصل هذه الرسائل إلى أصحابها، ولن تظهر هنا مرة أخرى.",
                    confirm: "أفرغ القائمة",
                  })) && settle.mutate("dismiss")
                }
              >
                تجاهلها
              </Button>
              <p className="basis-full text-xs text-text-muted">
                لا يُعاد إرسال رمز تحقق منتهٍ ولا رسالة مضى عليها أسبوع.
              </p>
            </div>
          </>
        )}
      </Card>
    </section>
  );
}
