import { useQuery } from "@tanstack/react-query";
import { Ban, CircleCheck, Hourglass } from "lucide-react";
import { Link, useLocation, useParams } from "react-router";

import { PortalShell } from "../../components/PortalShell";
import { Button, Card, EmptyState, Notice } from "../../components/ui";
import { api } from "../../lib/api";
import { formatClock } from "../../lib/exam";
import { count, N } from "../../lib/format";
import { ZONE } from "../../lib/time";

const at = new Intl.DateTimeFormat("ar-u-nu-latn", {
  timeZone: ZONE,
  weekday: "long",
  day: "numeric",
  month: "long",
  hour: "numeric",
  minute: "2-digit",
});

/** After an exam is handed in: that it arrived, and no score (owner, 2026-12-26). Board:
 *  StudentExamResult (phone) for the shell; its score and review are left out on purpose. */
export function ExamReceipt() {
  const { id = "" } = useParams();
  const receipt = useQuery({
    queryKey: ["attempt", id, "receipt"],
    queryFn: async () => {
      const { data, response } = await api.GET("/api/v1/exam-attempts/{public_id}/receipt", {
        params: { path: { public_id: id } },
      });
      return response.status === 404 ? null : (data ?? null);
    },
  });
  const r = receipt.data;
  // Answers the page could not deliver before the deadline (TakeExam, review C6).
  const state = useLocation().state as { unsent?: number; rejected?: number } | null;
  const unsent = state?.unsent ?? 0;
  // Answers the server refused for good (late, no going back, attempt closed; review R09).
  const rejected = state?.rejected ?? 0;
  const cancelled = r?.status === "invalidated";

  return (
    <PortalShell
      title={cancelled ? "أُلغيت المحاولة" : "سُلّمت إجاباتك"}
      back={{ label: "الاختبارات والامتحانات", to: "/exams" }}
    >
      {unsent > 0 && (
        <div className="mb-4">
          <Notice tone="warning">
            انتهى الوقت قبل أن تصل {count(unsent, N.answer)} إلى الخادم بسبب الاتصال؛ لم تُحتسب.
            راجع أستاذ المادة إن كان الانقطاع خارجًا عن إرادتك.
          </Notice>
        </div>
      )}
      {rejected > 0 && (
        <div className="mb-4">
          <Notice tone="warning">
            {rejected === 1
              ? "لم يقبل الخادم إجابة واحدة"
              : `لم تُقبل ${count(rejected, N.answer)}`}{" "}
            من إجاباتك (وصلت بعد انتهاء الوقت أو بعد تجاوز السؤال أو بعد إغلاق المحاولة)؛ لم تُحتسب.
            راجع أستاذ المادة إن رأيت ذلك خطأ.
          </Notice>
        </div>
      )}
      {receipt.isPending ? null : !r ? (
        <Card>
          <EmptyState icon={<Hourglass size={24} aria-hidden />} title="لا تسليم لعرضه">
            لم تُسلَّم هذه المحاولة بعد، أو ليست من محاولاتك.
          </EmptyState>
        </Card>
      ) : (
        <div className="mx-auto max-w-xl">
          <Card className="overflow-hidden">
            <div className="p-6 text-center">
              <span
                className={`mx-auto grid size-14 place-items-center rounded-full ${cancelled ? "bg-danger-soft text-danger-strong" : "bg-success-soft text-success-strong"}`}
              >
                {cancelled ? <Ban size={28} aria-hidden /> : <CircleCheck size={28} aria-hidden />}
              </span>
              <h2 className="mt-3 text-lg font-bold text-text">{r.exam_title}</h2>
              <p className="mt-1 text-sm text-text-muted">{r.course_name}</p>
              <p className="mt-4 text-sm leading-7 text-text">
                {cancelled
                  ? "أُلغيت هذه المحاولة ولا تُحتسب. راجع أستاذ المادة."
                  : "وصلت إجاباتك. لا تظهر الدرجة هنا؛ تجد نتيجتك النهائية في «نتائجي» بعد إعلانها."}
              </p>
            </div>
            <dl className="divide-y divide-border-soft border-t border-border-soft text-sm">
              {[
                ["وقت التسليم", r.submitted_at ? at.format(new Date(r.submitted_at)) : "—"],
                [
                  "الأسئلة المجابة",
                  `${r.answered.toLocaleString("ar-u-nu-latn")} من ${r.questions.toLocaleString("ar-u-nu-latn")}`,
                ],
                ["الوقت المستغرق", r.seconds === null ? "—" : formatClock(r.seconds * 1000)],
                [
                  "المحاولة",
                  `${r.attempt_no.toLocaleString("ar-u-nu-latn")} من ${r.max_attempts.toLocaleString("ar-u-nu-latn")}`,
                ],
              ].map(([label, value]) => (
                <div key={label} className="flex justify-between gap-3 px-4 py-3">
                  <dt className="text-text-muted">{label}</dt>
                  <dd className="font-medium text-text">{value}</dd>
                </div>
              ))}
            </dl>
          </Card>
          <Link to="/exams" className="mt-5 block">
            <Button variant="secondary" className="w-full">
              العودة إلى الاختبارات والامتحانات
            </Button>
          </Link>
        </div>
      )}
    </PortalShell>
  );
}
