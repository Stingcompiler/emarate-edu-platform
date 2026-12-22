import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Trash2 } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { DeleteEverythingDialog } from "../../components/DeleteEverything";
import { PortalShell } from "../../components/PortalShell";
import { FormDialog } from "../../components/FormDialog";
import { useToast } from "../../components/Toast";
import {
  Avatar,
  Button,
  Card,
  Field,
  Notice,
  SectionLabel,
  StatusBadge,
  problemMessage,
} from "../../components/ui";
import { api, ok, everyPage } from "../../lib/api";
import { useMe } from "../../lib/auth";
import { can } from "../../lib/nav";
import { initials, num } from "../../lib/reports";
import { STUDENT_STATUS } from "./StudentRecords";
import { count, N, levelSemester, ltr } from "../../lib/format";
import { ALL } from "../../components/Pager";

type Finished = "graduated" | "withdrawn" | "active";

const FINISH: Record<Finished, { button: string; body: string; done: string }> = {
  graduated: {
    button: "تسجيل التخرّج",
    body: "تُغلق مواد الطالب واختباراته وجلساته، وتبقى نتائجه وحسابه. ويمكنه التسجيل بالحساب نفسه في مرحلة جديدة.",
    done: "سُجّل الطالب متخرجًا",
  },
  withdrawn: {
    button: "تسجيل الانسحاب",
    body: "تُغلق مواد الطالب واختباراته وجلساته، وتبقى نتائجه وحسابه.",
    done: "سُجّل الطالب منسحبًا",
  },
  active: {
    button: "إعادة إلى «منتظم»",
    body: "لحالة سُجّلت خطأً: تعود مواد الطالب واختباراته متاحة له.",
    done: "عاد الطالب إلى «منتظم»",
  },
};

/** Graduated or withdrawn, with a reason, and back when recorded by mistake: the head
 *  registrar's (owner, 2026-12-23). Suspending stays with student affairs. */
function Finish({ student }: { student: { public_id: string; status: string } }) {
  const client = useQueryClient();
  const toast = useToast();
  const [asked, setAsked] = useState<Finished | null>(null);
  const [reason, setReason] = useState("");
  const [problem, setProblem] = useState("");
  const close = () => {
    setAsked(null);
    setReason("");
    setProblem("");
  };
  const save = useMutation({
    mutationFn: async (status: Finished) => {
      const { data, error } = await api.POST("/api/v1/students/{public_id}/finish", {
        params: { path: { public_id: student.public_id } },
        body: { status, reason: reason.trim() },
      });
      if (!data) throw error;
    },
    onSuccess: (_, status) => {
      void client.invalidateQueries({ queryKey: ["student", student.public_id] });
      void client.invalidateQueries({ queryKey: ["students"] });
      toast(FINISH[status].done);
      close();
    },
    onError: (error) => setProblem(problemMessage(error)),
  });
  if (student.status === "suspended")
    return (
      <p className="px-1 text-xs text-text-muted">
        الطالب موقوف: لا يُسجَّل تخرّجه أو انسحابه حتى ترفع شؤون الطلاب إيقافه.
      </p>
    );
  const choices: Finished[] = student.status === "active" ? ["graduated", "withdrawn"] : ["active"];
  return (
    <div className="flex flex-wrap gap-2">
      {choices.map((k) => (
        <Button key={k} size="sm" variant="secondary" onClick={() => setAsked(k)}>
          {FINISH[k].button}
        </Button>
      ))}
      {asked && (
        <FormDialog
          title={FINISH[asked].button}
          submit={save.isPending ? "جارٍ الحفظ…" : FINISH[asked].button}
          busy={save.isPending}
          onSubmit={() => {
            if (!reason.trim()) return setProblem("اكتب السبب: يُحفظ في سجل العمليات.");
            setProblem("");
            save.mutate(asked);
          }}
          onClose={close}
        >
          <p className="text-sm leading-6 text-text-muted">{FINISH[asked].body}</p>
          <Card>
            <Field
              label="السبب"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
            />
          </Card>
          {problem && <Notice>{problem}</Notice>}
        </FormDialog>
      )}
    </div>
  );
}

/** Board: HeadRegistrarStudent (phone); desktop derived — data beside enrolment. */
export function StudentRecord() {
  const { id = "" } = useParams();
  const me = useMe();
  const navigate = useNavigate();
  // The system admin deletes the student with everything they hold (owner, 2026-11-15).
  const [deleting, setDeleting] = useState(false);
  const student = useQuery({
    queryKey: ["student", id],
    queryFn: async () =>
      ok(await api.GET("/api/v1/students/{public_id}", { params: { path: { public_id: id } } })) ??
      null,
  });
  const enrollments = useQuery({
    queryKey: ["enrollments", "student", id],
    enabled: can(me.data, "enrollment.manage"),
    queryFn: async () =>
      everyPage((page) =>
        api.GET("/api/v1/enrollments", {
          params: { query: { student_record__public_id: id, page_size: 100, page } },
        }),
      ),
  });
  const cases = useQuery({
    queryKey: ["cases", "student", id],
    enabled: can(me.data, "cases.view"),
    queryFn: async () =>
      everyPage((page) =>
        api.GET("/api/v1/cases", {
          params: { query: { ...ALL, page, student_record__public_id: id } },
        }),
      ),
  });
  const s = student.data;
  const current = (enrollments.data ?? []).filter((e) => e.status === "active");
  const hours = current.reduce(
    (n, e) => n + (e.offering_detail.course_detail.credit_hours ?? 0),
    0,
  );
  return (
    <PortalShell
      title={s?.full_name_ar ?? "ملف طالب"}
      subtitle={
        s
          ? `${ltr(s.university_number)} · ${s.program_name} · ${levelSemester(s.level, s.semester)}`
          : undefined
      }
      back={{ label: "سجل الطلاب", to: "/students" }}
      titleAction={
        s && can(me.data, "records.delete_all") ? (
          <Button size="sm" variant="danger" onClick={() => setDeleting(true)}>
            <Trash2 size={16} aria-hidden />
            حذف الطالب
          </Button>
        ) : undefined
      }
    >
      {deleting && (
        <DeleteEverythingDialog
          kind="student"
          ids={[id]}
          onDone={() => navigate("/students", { replace: true })}
          onClose={() => setDeleting(false)}
        />
      )}
      {s && (
        <div className="lg:grid lg:grid-cols-2 lg:items-start lg:gap-6">
          <div className="space-y-4">
            <Card className="flex items-center gap-3 p-4">
              <Avatar text={initials(s.full_name_ar)} size="xl" tone="primary" />
              <span className="min-w-0 flex-1">
                <b className="block text-text">{s.full_name_ar}</b>
                {s.full_name_en && (
                  <span dir="ltr" className="block text-xs text-text-muted">
                    {s.full_name_en}
                  </span>
                )}
              </span>
              <StatusBadge
                status={
                  // A graduate is no refusal: red is a suspension's alone.
                  s.status === "active"
                    ? "approved"
                    : s.status === "suspended"
                      ? "rejected"
                      : "closed"
                }
                label={STUDENT_STATUS[s.status] ?? s.status}
              />
            </Card>
            {can(me.data, "students.finish") && <Finish student={s} />}
            <SectionLabel>بيانات الاتصال</SectionLabel>
            <Card className="divide-y divide-border-soft text-sm">
              {[
                [
                  "البريد الرسمي",
                  s.email ? (
                    <bdi key="e" className="break-all">
                      {s.email}
                    </bdi>
                  ) : (
                    "—"
                  ),
                ],
                ["الهاتف", s.phone_e164 ? <bdi key="p">{s.phone_e164}</bdi> : "—"],
                [
                  "تاريخ الميلاد",
                  s.birth_date
                    ? new Date(s.birth_date).toLocaleDateString("ar-u-nu-latn", {
                        day: "numeric",
                        month: "long",
                        year: "numeric",
                      })
                    : "—",
                ],
                ["القسم", s.department_name],
                ["الحساب", s.has_account ? "مفعّل" : "لم يسجّل بعد"],
              ].map(([k, v]) => (
                <p key={String(k)} className="flex justify-between gap-3 px-4 py-2.5">
                  <span className="text-text-muted">{k}</span>
                  <span className="min-w-0 break-words font-medium">{v}</span>
                </p>
              ))}
            </Card>
          </div>
          <div className="mt-6 space-y-4 lg:mt-0">
            {enrollments.data && (
              <>
                <SectionLabel>
                  التسجيل · {count(current.length, N.course)} · {count(hours, N.hour)}
                </SectionLabel>
                <Card className="divide-y divide-border-soft text-sm">
                  {enrollments.data.map((e) => (
                    <div key={e.id} className="flex items-center justify-between gap-3 px-4 py-2.5">
                      <span>
                        <bdi className="font-mono text-xs text-text-muted">
                          {e.offering_detail.course_detail.code}
                        </bdi>{" "}
                        {e.offering_detail.course_detail.name_ar}
                      </span>
                      <StatusBadge
                        status={e.status === "active" ? "approved" : "closed"}
                        label={
                          e.status === "active"
                            ? "فعّال"
                            : e.status === "dropped"
                              ? "منسحب"
                              : "مكتمل"
                        }
                      />
                    </div>
                  ))}
                  {!enrollments.data.length && (
                    <p className="px-4 py-3 text-text-muted">غير مسجل في مواد.</p>
                  )}
                </Card>
              </>
            )}
            {cases.data && (
              <>
                <SectionLabel>الحالات · {num(cases.data.length)}</SectionLabel>
                <Card className="divide-y divide-border-soft text-sm">
                  {cases.data.map((c) => (
                    <Link
                      key={c.public_id}
                      to={`/cases/${c.public_id}`}
                      className="flex items-center justify-between gap-3 px-4 py-2.5 hover:bg-surface-alt"
                    >
                      <span>{c.title}</span>
                      <StatusBadge
                        status={c.status}
                        label={
                          c.status === "open"
                            ? "مفتوحة"
                            : c.status === "decided"
                              ? "صدر قرار"
                              : "مقفلة"
                        }
                      />
                    </Link>
                  ))}
                  {!cases.data.length && <p className="px-4 py-3 text-text-muted">لا حالات.</p>}
                </Card>
              </>
            )}
            {can(me.data, "results.view") && (
              <Link
                to={`/print/transcript/${encodeURIComponent(s.university_number)}`}
                className="block rounded-lg bg-surface p-4 text-sm font-semibold text-primary shadow-sm hover:bg-surface-alt"
              >
                السجل الأكاديمي (طباعة / PDF)
              </Link>
            )}
          </div>
        </div>
      )}
    </PortalShell>
  );
}
