import { useQuery } from "@tanstack/react-query";
import { Check, Hourglass, Minus, X } from "lucide-react";
import { Link, useLocation, useParams } from "react-router";

import { PortalShell } from "../../components/PortalShell";
import { Button, Card, EmptyState, Notice, StatusBadge } from "../../components/ui";
import { api } from "../../lib/api";
import { formatClock, textParts } from "../../lib/exam";
import { count, N } from "../../lib/format";
import { ZONE } from "../../lib/time";

type Review = {
  order: number;
  text: string;
  type: string;
  choices: Record<string, string>;
  your_answer: unknown;
  correct_answer: unknown;
  is_correct: boolean;
  /** Some of the marks, not all. */
  partial?: boolean;
  marks_awarded?: string | null;
  explanation: string;
};

const closes = new Intl.DateTimeFormat("ar-u-nu-latn", {
  timeZone: ZONE,
  weekday: "long",
  day: "numeric",
  month: "long",
  hour: "numeric",
  minute: "2-digit",
});

function show(value: unknown, choices: Record<string, string>): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "boolean") return value ? "صح" : "خطأ";
  if (Array.isArray(value)) return value.map((v) => choices[String(v)] ?? v).join("، ");
  return choices[String(value)] ?? String(value);
}

/** Board: StudentExamResult (phone). Desktop: derived — the same summary and review, wider. */
export function ExamResult() {
  const { id = "" } = useParams();
  const result = useQuery({
    queryKey: ["attempt", id, "result"],
    queryFn: async () => {
      const { data, response } = await api.GET("/api/v1/exam-attempts/{public_id}/result", {
        params: { path: { public_id: id } },
      });
      return response.status === 404 ? null : data;
    },
  });
  const r = result.data;
  // Answers the page could not deliver before the deadline (TakeExam, review C6).
  const state = useLocation().state as { unsent?: number; rejected?: number } | null;
  const unsent = state?.unsent ?? 0;
  // Answers the server refused for good (late, no going back, attempt closed; review R09).
  const rejected = state?.rejected ?? 0;

  return (
    <PortalShell title="نتيجة الاختبار" back={{ label: "الاختبارات", to: "/exams" }}>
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
      {result.isPending ? null : !r ? (
        <Card>
          <EmptyState icon={<Hourglass size={24} aria-hidden />} title="أُرسل اختبارك">
            تظهر النتيجة وفق إعداد الأستاذ — بعد إغلاق الاختبار أو عند نشرها.
          </EmptyState>
        </Card>
      ) : (
        // Desktop: the score stays in view beside the answer review.
        <div className="lg:grid lg:grid-cols-[20rem_minmax(0,1fr)] lg:items-start lg:gap-6">
          <div className="lg:sticky lg:top-6">
            <Card className="p-5 text-center">
              <p className="text-sm text-text-muted">
                {r.course_name} · {r.exam_title}
              </p>
              <p className="mt-2 text-5xl font-bold text-text">
                {r.score !== null ? Number(r.score).toLocaleString("ar-u-nu-latn") : "—"}
                <span className="text-2xl text-text-muted">
                  {" "}
                  / {Number(r.total).toLocaleString("ar-u-nu-latn")}
                </span>
              </p>
              <div className="mt-3 flex justify-center">
                {r.passed === null ? (
                  <StatusBadge status="pending" label={`بانتظار تصحيح ${r.pending_review} سؤال`} />
                ) : (
                  <StatusBadge
                    status={r.passed ? "pass" : "fail"}
                    label={r.passed ? "ناجح" : "راسب"}
                  />
                )}
              </div>
              <p className="mt-3 text-xs text-text-muted">
                {r.seconds !== null && `استغرقت ${formatClock(r.seconds * 1000)} · `}محاولة{" "}
                {r.attempt_no} من {r.max_attempts}
              </p>
            </Card>
            <Card
              className={`mt-3 grid divide-x divide-border-soft text-center ${r.partial ? "grid-cols-4" : "grid-cols-3"}`}
            >
              {[
                { n: r.correct, l: "صحيح" },
                // Only when some answer earned part of its marks (a graded essay).
                ...(r.partial ? [{ n: r.partial, l: "جزئي" }] : []),
                { n: r.wrong, l: "خطأ" },
                { n: r.blank, l: "بلا إجابة" },
              ].map((s) => (
                <div key={s.l} className="py-3">
                  <p className="text-xl font-bold text-text">
                    {s.n.toLocaleString("ar-u-nu-latn")}
                  </p>
                  <p className="text-xs text-text-muted">{s.l}</p>
                </div>
              ))}
            </Card>
          </div>
          <div>
            {r.answers_pending && (
              <div className="mt-6 lg:mt-0">
                <Notice tone="info">
                  {r.answers_after
                    ? `تظهر الإجابات الصحيحة بعد إغلاق الاختبار: ${closes.format(new Date(r.answers_after))}.`
                    : "تظهر الإجابات الصحيحة حين ينتهي آخر طالب من الاختبار."}
                </Notice>
              </div>
            )}
            {r.review && (
              <>
                <h2 className="mb-2 mt-6 px-1 text-xs font-semibold text-text-muted lg:mt-0">
                  مراجعة الإجابات
                </h2>
                <Card className="divide-y divide-border-soft">
                  {(r.review as unknown as Review[]).map((q) => (
                    <div key={q.order} className="flex gap-3 px-4 py-3">
                      <span
                        className={`grid size-7 shrink-0 place-items-center rounded-full ${q.is_correct ? "bg-success-soft text-success-strong" : q.partial ? "bg-warning-soft text-warning-strong" : "bg-danger-soft text-danger-strong"}`}
                      >
                        {q.is_correct ? (
                          <Check size={16} aria-label="صحيح" />
                        ) : q.partial ? (
                          <Minus size={16} aria-label="صحيح جزئيًا" />
                        ) : (
                          <X size={16} aria-label="خطأ" />
                        )}
                      </span>
                      <div className="min-w-0 text-sm">
                        {textParts(q.text).map((part, i) =>
                          part.code ? (
                            <pre
                              key={i}
                              dir="ltr"
                              tabIndex={0}
                              aria-label="كود"
                              className="mt-2 overflow-x-auto rounded-lg bg-navy-800 p-3 font-mono text-xs leading-relaxed text-navy-50"
                            >
                              {part.value}
                            </pre>
                          ) : (
                            part.value.trim() && (
                              <p key={i} className="whitespace-pre-line font-semibold text-text">
                                {i === 0 && `${q.order.toLocaleString("ar-u-nu-latn")}. `}
                                {part.value}
                              </p>
                            )
                          ),
                        )}
                        <p className="mt-1 text-text-muted">
                          إجابتك: <span dir="auto">{show(q.your_answer, q.choices)}</span>
                          {q.partial && q.marks_awarded && (
                            <>
                              {" "}
                              · نلت {Number(q.marks_awarded).toLocaleString("ar-u-nu-latn")} درجة
                            </>
                          )}
                          {!q.is_correct && q.correct_answer !== null && (
                            <>
                              {" "}
                              · الصحيح: <span dir="auto">{show(q.correct_answer, q.choices)}</span>
                            </>
                          )}
                        </p>
                        {q.explanation && (
                          <p className="mt-1 text-xs leading-relaxed text-text-muted">
                            شرح الأستاذ: {q.explanation}
                          </p>
                        )}
                      </div>
                    </div>
                  ))}
                </Card>
              </>
            )}
            <Link to="/exams" className="mt-5 block">
              <Button variant="secondary" className="w-full">
                العودة إلى الاختبارات
              </Button>
            </Link>
          </div>
        </div>
      )}
    </PortalShell>
  );
}
