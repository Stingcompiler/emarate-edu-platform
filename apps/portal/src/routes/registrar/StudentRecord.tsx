import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Trash2 } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { DeleteEverythingDialog } from "../../components/DeleteEverything";
import { PortalShell } from "../../components/PortalShell";
import { useConfirm } from "../../components/Confirm";
import { EnrollDialog, useDropCourse } from "../../components/EnrollCourse";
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
import { count, N, levelSemester, ltr, programTrack } from "../../lib/format";
import { ALL } from "../../components/Pager";
import { ZONE } from "../../lib/time";

type Change = "suspended" | "reinstated" | "graduated" | "withdrawn" | "active";

const CHANGE: Record<Change, { button: string; body: string; done: string }> = {
  suspended: {
    button: "إيقاف الطالب",
    body: "تُغلق مواد الطالب واختباراته وامتحاناته وجلساته حتى يُرفع الإيقاف، وتبقى نتائجه وحسابه.",
    done: "أُوقف الطالب",
  },
  reinstated: {
    button: "رفع الإيقاف",
    body: "يعود الطالب إلى «منتظم»، وتعود مواده واختباراته وامتحاناته وجلساته متاحة له.",
    done: "رُفع الإيقاف وعاد الطالب إلى «منتظم»",
  },
  graduated: {
    button: "تسجيل التخرّج",
    body: "تُغلق مواد الطالب واختباراته وامتحاناته وجلساته، وتبقى نتائجه وحسابه. ويمكنه التسجيل بالحساب نفسه في مرحلة جديدة.",
    done: "سُجّل الطالب متخرجًا",
  },
  withdrawn: {
    button: "تسجيل الانسحاب",
    body: "تُغلق مواد الطالب واختباراته وامتحاناته وجلساته، وتبقى نتائجه وحسابه.",
    done: "سُجّل الطالب منسحبًا",
  },
  active: {
    button: "إعادة إلى «منتظم»",
    body: "لحالة سُجّلت خطأً: تعود مواد الطالب واختباراته وامتحاناته متاحة له.",
    done: "عاد الطالب إلى «منتظم»",
  },
};

/** What the reader may change in the student's status, each with a reason. Suspending and
 *  reinstating are student affairs'; graduated or withdrawn, and back when recorded by mistake,
 *  the head registrar's (owner, 2026-12-23). */
function StatusChange({
  student,
  suspends,
  finishes,
}: {
  student: { public_id: string; status: string };
  suspends: boolean;
  finishes: boolean;
}) {
  const client = useQueryClient();
  const toast = useToast();
  const [asked, setAsked] = useState<Change | null>(null);
  const [reason, setReason] = useState("");
  const [problem, setProblem] = useState("");
  const close = () => {
    setAsked(null);
    setReason("");
    setProblem("");
  };
  const save = useMutation({
    mutationFn: async (change: Change) => {
      const params = { path: { public_id: student.public_id } };
      const said = reason.trim();
      const { data, error } =
        change === "suspended" || change === "reinstated"
          ? await api.POST("/api/v1/students/{public_id}/status", {
              params,
              body: { status: change === "suspended" ? "suspended" : "active", reason: said },
            })
          : await api.POST("/api/v1/students/{public_id}/finish", {
              params,
              body: { status: change, reason: said },
            });
      if (!data) throw error;
    },
    onSuccess: (_, change) => {
      void client.invalidateQueries({ queryKey: ["student", student.public_id] });
      void client.invalidateQueries({ queryKey: ["students"] });
      toast(CHANGE[change].done);
      close();
    },
    onError: (error) => setProblem(problemMessage(error)),
  });
  const { status } = student;
  const suspended = status === "suspended";
  const choices: Change[] = [];
  if (suspends && suspended) choices.push("reinstated");
  if (suspends && status === "active") choices.push("suspended");
  if (finishes && status === "active") choices.push("graduated", "withdrawn");
  if (finishes && !suspended && status !== "active") choices.push("active");
  return (
    <>
      {choices.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {choices.map((k) => (
            <Button key={k} size="sm" variant="secondary" onClick={() => setAsked(k)}>
              {CHANGE[k].button}
            </Button>
          ))}
        </div>
      )}
      {finishes && suspended && (
        <p className="px-1 text-xs text-text-muted">
          {suspends
            ? "الطالب موقوف: ارفع إيقافه أولًا لتسجيل تخرّجه أو انسحابه."
            : "الطالب موقوف: لا يُسجَّل تخرّجه أو انسحابه حتى ترفع شؤون الطلاب إيقافه."}
        </p>
      )}
      {asked && (
        <FormDialog
          title={CHANGE[asked].button}
          submit={save.isPending ? "جارٍ الحفظ…" : CHANGE[asked].button}
          busy={save.isPending}
          onSubmit={() => {
            if (!reason.trim()) return setProblem("اكتب السبب: يُحفظ في سجل العمليات.");
            setProblem("");
            save.mutate(asked);
          }}
          onClose={close}
        >
          <p className="text-sm leading-6 text-text-muted">{CHANGE[asked].body}</p>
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
    </>
  );
}

/** Board: HeadRegistrarStudent (phone); desktop derived — data beside enrolment. */
export function StudentRecord() {
  const { id = "" } = useParams();
  const me = useMe();
  const navigate = useNavigate();
  // The system admin deletes the student with everything they hold (owner, 2026-11-15).
  const [deleting, setDeleting] = useState(false);
  const confirm = useConfirm();
  const [enrolling, setEnrolling] = useState(false);
  const drop = useDropCourse();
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
          ? `${ltr(s.university_number)} · ${programTrack(s.program_name, s.track_name)} · ${levelSemester(s.level, s.semester)}`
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
      {s && enrolling && (
        <EnrollDialog
          student={s.public_id}
          enrolled={current.map((e) => e.offering)}
          onClose={() => setEnrolling(false)}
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
            <StatusChange
              student={s}
              suspends={can(me.data, "students.status")}
              finishes={can(me.data, "students.finish")}
            />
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
                        timeZone: ZONE,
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
                <div className="flex flex-wrap items-center justify-between gap-x-3">
                  <SectionLabel>
                    التسجيل · {count(current.length, N.course)} · {count(hours, N.hour)}
                  </SectionLabel>
                  <Button
                    size="sm"
                    variant="secondary"
                    className="mb-2"
                    onClick={() => setEnrolling(true)}
                    disabled={s.status !== "active"}
                    why={
                      s.status !== "active" ? "التسجيل في المواد للطالب المنتظم وحده" : undefined
                    }
                  >
                    تسجيل في مادة
                  </Button>
                </div>
                {drop.isError && <Notice>{problemMessage(drop.error)}</Notice>}
                <Card className="divide-y divide-border-soft text-sm">
                  {enrollments.data.map((e) => (
                    <div key={e.id} className="flex items-center justify-between gap-3 px-4 py-2.5">
                      <span className="min-w-0">
                        <bdi className="font-mono text-xs text-text-muted">
                          {e.offering_detail.course_detail.code}
                        </bdi>{" "}
                        {e.offering_detail.course_detail.name_ar}
                        {e.status === "active" && (
                          <button
                            type="button"
                            aria-label={`سحب من ${e.offering_detail.course_detail.name_ar}`}
                            disabled={drop.isPending}
                            onClick={async () =>
                              (await confirm({
                                title: `سحب الطالب من «${e.offering_detail.course_detail.name_ar}»؟`,
                                body: "تختفي المادة من «موادي» عند الطالب، ويبقى تسجيله في سجله منسحبًا. يمكن تسجيله فيها من جديد.",
                                confirm: "سحب من المادة",
                              })) && drop.mutate(e.id)
                            }
                            className="tap-44 block text-xs font-semibold text-danger-strong hover:underline"
                          >
                            سحب من المادة
                          </button>
                        )}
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
