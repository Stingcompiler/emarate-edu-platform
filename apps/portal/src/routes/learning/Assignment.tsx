import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Paperclip, Pencil, Trash2, Upload } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { useConfirm } from "../../components/Confirm";
import { PortalShell } from "../../components/PortalShell";
import {
  Button,
  Card,
  Notice,
  SectionLabel,
  StatusBadge,
  problemMessage,
} from "../../components/ui";
import { api, ok, okOrNone, everyPage } from "../../lib/api";
import { when, count, N, score } from "../../lib/format";
import { dueLabel, fmtSize, openFile, useCourse, isCourseStaff } from "../../lib/learning";
import { formData, postWithProgress } from "../../lib/upload";
import { type Upload as UploadItem, UploadStatus } from "../../components/UploadStatus";
import { ALL } from "../../components/Pager";
import { useToast } from "../../components/Toast";
import { clearDraft, readDraft, writeDraft } from "../../lib/localDraft";
import { useUnsavedChanges } from "../../lib/useUnsavedChanges";
import { WhenEmpty } from "../../components/WhenEmpty";
import { useMe } from "../../lib/auth";
import { yourTime, ZONE } from "../../lib/time";

const absolute = (iso: string) =>
  [
    new Date(iso).toLocaleString("ar-u-nu-latn", {
      timeZone: ZONE,
      weekday: "long",
      day: "numeric",
      month: "long",
      hour: "numeric",
      minute: "2-digit",
    }),
    yourTime(iso),
  ]
    .filter(Boolean)
    .join(" · ");

/** Boards: StudentAssignment (student); staff see the submissions (TeacherGrading). */
export function Assignment() {
  const { id = "" } = useParams();
  const path = { params: { path: { public_id: id } } };
  const assignment = useQuery({
    queryKey: ["assignment", id],
    queryFn: async () => ok(await api.GET("/api/v1/assignments/{public_id}", path)) ?? null,
  });
  const a = assignment.data;
  const course = useCourse(a?.offering).data;
  const staff = isCourseStaff(course);
  const confirm = useConfirm();
  const navigate = useNavigate();
  // With its submissions and grades once students have submitted, said in so many words
  // (owner, 2026-11-16).
  const remove = useMutation({
    mutationFn: async (withSubmissions: boolean) => {
      const { error, response } = await api.DELETE("/api/v1/assignments/{public_id}", {
        params: {
          path: { public_id: id },
          query: (withSubmissions ? { with_submissions: true } : {}) as never,
        },
      });
      if (!response.ok) throw error;
    },
    onSuccess: () => navigate(a ? `/courses/${a.offering}` : "/", { replace: true }),
  });
  const submitted = a?.can?.submissions ?? 0;
  return (
    <PortalShell
      title={a?.title ?? "واجب"}
      titleAction={
        staff ? (
          <span className="flex flex-wrap items-center gap-2">
            <Link to={`/assignments/${id}/edit`}>
              <Button size="sm" variant="secondary" className="whitespace-nowrap">
                <Pencil size={16} aria-hidden />
                تعديل
              </Button>
            </Link>
            {a?.can?.delete && (
              <Button
                size="sm"
                variant="secondary"
                className="whitespace-nowrap text-danger-strong"
                disabled={remove.isPending}
                onClick={async () => {
                  if (
                    await confirm({
                      title: `حذف الواجب «${a.title}»؟`,
                      body: submitted
                        ? `سلّم فيه ${count(submitted, N.student)}: تُحذف تسليماتهم ودرجاتهم وملفاتهم معه، ولا يمكن التراجع. ويبقى في سجل العمليات من سلّم ودرجته.`
                        : "لم يسلّم فيه أحد بعد. لا يمكن التراجع.",
                      confirm: submitted ? "حذف الواجب والتسليمات" : "حذف الواجب",
                    })
                  )
                    remove.mutate(submitted > 0);
                }}
              >
                <Trash2 size={16} aria-hidden />
                حذف الواجب
              </Button>
            )}
          </span>
        ) : undefined
      }
      subtitle={
        a
          ? `${a.course_name} · ${count(Number(a.max_grade), N.mark)} · حتى ${absolute(a.due_at)}`
          : undefined
      }
      back={a ? { label: a.course_name, to: `/courses/${a.offering}` } : undefined}
    >
      {remove.isError && (
        <div className="mb-3">
          <Notice>{problemMessage(remove.error)}</Notice>
        </div>
      )}
      {a &&
        (staff ? (
          <Submissions id={id} max={a.max_grade ?? "0"} deletes={!!a.can?.delete_submissions} />
        ) : (
          <StudentView a={a} />
        ))}
    </PortalShell>
  );
}

type A = NonNullable<Awaited<ReturnType<typeof loadAssignment>>>;
async function loadAssignment(id: string) {
  return ok(
    await api.GET("/api/v1/assignments/{public_id}", { params: { path: { public_id: id } } }),
  );
}

function StudentView({ a }: { a: A }) {
  const client = useQueryClient();
  const path = { params: { path: { public_id: a.public_id } } };
  const mine = useQuery({
    queryKey: ["assignment", a.public_id, "mine"],
    queryFn: async () =>
      // Not handed in yet is a 404 from the API: an empty state here, not an error.
      okOrNone(await api.GET("/api/v1/assignments/{public_id}/my-submission", path)),
  });
  const s = mine.data;
  const now = Date.now();
  const due = new Date(a.due_at).getTime();
  // A late window saved without an end (before the editor required one) stays open, as the
  // server takes the work (review 2026-11); new ones always have an end.
  const hardEnd =
    a.late_policy === "none"
      ? due
      : a.late_until
        ? new Date(a.late_until).getTime()
        : Number.POSITIVE_INFINITY;
  const closed = a.status === "closed" || now > hardEnd;
  const canSubmit = !closed && (!s || (a.allow_resubmission && !s.grade));
  // Past the due date in a late window: the time left is to the window's end.
  const left = Math.max(0, (due < now ? hardEnd : due) - now);
  // Past due with a window that has no end: nothing to count down.
  const openEnded = due < now && !Number.isFinite(hardEnd);
  const types = a.submission_types ?? [];
  return (
    <div className="lg:grid lg:grid-cols-[minmax(0,1fr)_380px] lg:items-start lg:gap-6">
      <div className="space-y-4">
        {closed ? (
          // Closed: no zero countdown and no talk of resubmitting (review 2026-09-29).
          <div className="rounded-lg bg-surface-alt p-4 text-sm">
            <p className="font-semibold text-text">أُغلق التسليم</p>
            <p className="mt-1 text-text-muted">
              كان الموعد {absolute(a.due_at)}
              {s ? " · تسليمك محفوظ أدناه" : " · لم يُسلَّم شيء"}
            </p>
          </div>
        ) : (
          <div className="flex items-center gap-4 rounded-lg bg-header p-4 text-white shadow-sm">
            {!openEnded && (
              <>
                <div className="text-center">
                  <p className="text-2xl font-bold">
                    {Math.floor(left / 86_400_000).toLocaleString("ar-u-nu-latn")}
                  </p>
                  <p className="text-[11px] text-navy-200">يوم</p>
                </div>
                <div className="text-center">
                  <p className="text-2xl font-bold">
                    {Math.floor((left % 86_400_000) / 3_600_000).toLocaleString("ar-u-nu-latn")}
                  </p>
                  <p className="text-[11px] text-navy-200">ساعة</p>
                </div>
                {/* Minutes too: under an hour left read «0 يوم 0 ساعة» (test 2026-11-02). */}
                <div className="text-center">
                  <p className="text-2xl font-bold">
                    {Math.floor((left % 3_600_000) / 60_000).toLocaleString("ar-u-nu-latn")}
                  </p>
                  <p className="text-[11px] text-navy-200">دقيقة</p>
                </div>
              </>
            )}
            <p className="flex-1 text-sm text-navy-100">
              {due < now
                ? `بعد الموعد — ${a.late_policy === "penalty" ? `يُقبل بخصم ${a.late_penalty_percent}٪` : "يُقبل ويُعلَّم متأخرًا"}${openEnded ? "" : ` حتى ${absolute(new Date(hardEnd).toISOString())}`}`
                : `متبقٍ على التسليم · ${dueLabel(a.due_at)}`}
              {a.allow_resubmission
                ? due < now
                  ? " · يُسمح بإعادة التسليم"
                  : " · يُسمح بإعادة التسليم حتى الموعد"
                : ""}
            </p>
          </div>
        )}
        {a.description && (
          <Card className="whitespace-pre-line p-4 text-sm leading-7 text-text">
            {a.description}
          </Card>
        )}
        {(types.length > 0 || (a.link_fields ?? []).length > 0) && (
          <>
            <SectionLabel>ما يجب تسليمه</SectionLabel>
            <Card className="divide-y divide-border-soft text-sm">
              {types.includes("file") && (
                <p className="px-4 py-3">
                  ملف{" "}
                  {a.allowed_extensions?.length ? (
                    <bdi>({a.allowed_extensions.join(", ")})</bdi>
                  ) : (
                    ""
                  )}{" "}
                  · حتى <bdi>{a.max_file_size_mb} MB</bdi> · {count(a.max_files, N.file)} كحد أقصى
                </p>
              )}
              {(a.link_fields ?? []).map((f) => (
                <p key={f.label} className="px-4 py-3">
                  رابط: {f.label}
                  {f.required ? "" : " · اختياري"}
                </p>
              ))}
              {types.includes("text") && <p className="px-4 py-3">نص / ملاحظة</p>}
            </Card>
          </>
        )}
        <SectionLabel>تسليمي</SectionLabel>
        {s ? (
          <Card className="space-y-2 p-4 text-sm">
            <p className="font-semibold text-text">
              الإصدار {s.current_version.version_no.toLocaleString("ar-u-nu-latn")} —{" "}
              {s.current_version.is_late ? "متأخر" : "في الوقت"}
            </p>
            <p className="text-xs text-text-muted">
              {when(s.current_version.submitted_at)} · الإصدارات المحفوظة:{" "}
              {s.versions_count.toLocaleString("ar-u-nu-latn")}
            </p>
            {s.current_version.content && (
              <p dir="auto" className="whitespace-pre-line rounded-lg bg-surface-alt p-3">
                {s.current_version.content}
              </p>
            )}
            {((s.current_version.files as string[]) ?? []).map((f) => (
              <button
                key={f}
                type="button"
                onClick={() => openFile(f)}
                className="flex items-center gap-2 text-primary"
              >
                <Paperclip size={14} aria-hidden /> ملف مرفق
              </button>
            ))}
            {Object.entries((s.current_version.links as Record<string, string>) ?? {}).map(
              ([k, v]) => (
                <a
                  key={k}
                  href={v}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="block text-primary"
                  dir="ltr"
                >
                  {k}: {v}
                </a>
              ),
            )}
            {s.grade && s.grade.status === "approved" && (
              <div className="mt-2 rounded-lg bg-success-soft p-3 text-success-strong">
                <b className="text-lg">{score(s.grade.final_score, a.max_grade ?? 0)}</b>
                {Number(s.grade.final_score) !== Number(s.grade.score) && (
                  // The late penalty, said: otherwise 9 of a 10 the teacher gave looks wrong.
                  <p className="text-xs">
                    بعد خصم التأخير {a.late_penalty_percent}٪ من{" "}
                    {Number(s.grade.score).toLocaleString("ar-u-nu-latn")}
                  </p>
                )}
                {s.grade.feedback && <p className="mt-1 text-sm">«{s.grade.feedback}»</p>}
              </div>
            )}
          </Card>
        ) : (
          <Card className="p-4 text-sm text-text-muted">
            لم تسلّم بعد — يظهر هنا كل إصدار تسلّمه.
          </Card>
        )}
      </div>
      <aside className="mt-6 lg:mt-0">
        {canSubmit ? (
          <SubmitForm
            key={a.public_id}
            a={a}
            again={!!s}
            onDone={() => {
              void client.invalidateQueries({ queryKey: ["assignment", a.public_id] });
              void client.invalidateQueries({ queryKey: ["assignments"] });
            }}
          />
        ) : (
          <Notice tone="info">
            {closed
              ? "أُغلق التسليم."
              : s?.grade
                ? "صُحِّح التسليم؛ لا يمكن إعادة التسليم."
                : "لا تُقبل إعادة التسليم لهذا الواجب."}
          </Notice>
        )}
      </aside>
    </div>
  );
}

function SubmitForm({ a, again, onDone }: { a: A; again: boolean; onDone: () => void }) {
  // What is written stays on this device until it is handed in (UX audit 2026-12-23): leaving
  // the page, a closed tab or a lost connection no longer loses an answer. Per person: college
  // computers are shared.
  const me = useMe();
  const draftId = `submission:${me.data?.public_id}:${a.public_id}`;
  const [draft] = useState(
    () => readDraft<{ content: string; links: Record<string, string> }>(draftId)?.value,
  );
  const [content, setContent] = useState(draft?.content ?? "");
  const [files, setFiles] = useState<File[]>([]);
  const [links, setLinks] = useState<Record<string, string>>(draft?.links ?? {});
  const written = !!content.trim() || Object.values(links).some((v) => v.trim());
  const [stored, setStored] = useState(true);
  useEffect(() => {
    if (written) setStored(writeDraft(draftId, { content, links }, true));
    else clearDraft(draftId);
  }, [draftId, written, content, links]);
  // Chosen files cannot be kept: leaving asks first.
  const unsaved = useUnsavedChanges(files.length > 0 || (written && !stored));
  const input = useRef<HTMLInputElement>(null);
  const types = a.submission_types ?? [];
  const toast = useToast();
  // Each file's upload as it goes (owner, 2026-10-30): bytes, percentage, then its result.
  const [uploads, setUploads] = useState<UploadItem[]>([]);
  const mark = (i: number, u: UploadItem) =>
    setUploads((list) => list.map((old, j) => (j === i ? u : old)));
  const submit = useMutation({
    mutationFn: async () => {
      const ids: string[] = [];
      setUploads(files.map((f) => ({ state: "uploading", name: f.name, progress: null })));
      for (const [i, file] of files.entries()) {
        try {
          const data = await postWithProgress<{ public_id: string }>(
            "/api/v1/files",
            formData({ file, purpose: "submission", offering: String(a.offering) }),
            (progress) => mark(i, { state: "uploading", name: file.name, progress }),
          );
          mark(i, { state: "done", name: file.name });
          ids.push(data.public_id);
        } catch (error) {
          mark(i, { state: "error", name: file.name, message: problemMessage(error) });
          throw error;
        }
      }
      const { data, error } = await api.POST("/api/v1/assignments/{public_id}/submit", {
        params: { path: { public_id: a.public_id } },
        body: {
          content,
          files: ids,
          links: Object.fromEntries(Object.entries(links).filter(([, v]) => v.trim())),
        },
      });
      if (!data) throw error;
    },
    onSuccess: () => {
      toast("سُلِّم الواجب");
      unsaved.saved();
      setContent("");
      setFiles([]);
      setLinks({});
      setUploads([]);
      onDone();
    },
  });
  return (
    <Card className="space-y-3 p-4">
      <p className="font-semibold text-text">
        {again ? "إعادة التسليم — إصدار جديد" : "تسليم الواجب"}
      </p>
      {types.includes("file") && (
        <>
          <button
            type="button"
            onClick={() => input.current?.click()}
            className="flex w-full flex-col items-center gap-1 rounded-md border-2 border-dashed border-border p-5 text-sm text-text-muted hover:bg-surface-alt"
          >
            <Upload size={22} aria-hidden />
            اضغط لاختيار ملف أو التقاط صورة
            <span className="text-xs">
              {a.allowed_extensions?.length
                ? a.allowed_extensions.join(", ").toUpperCase()
                : "PDF, JPG, PNG"}{" "}
              · حتى <bdi>{a.max_file_size_mb} MB</bdi>
            </span>
          </button>
          <input
            ref={input}
            type="file"
            multiple
            hidden
            accept={a.allowed_extensions?.map((e) => `.${e}`).join(",") || undefined}
            onChange={(e) => setFiles(Array.from(e.target.files ?? []).slice(0, a.max_files ?? 3))}
          />
          {uploads.length
            ? uploads.map((u, i) => (
                <UploadStatus
                  key={`${u.name}-${i}`}
                  upload={u}
                  onRetry={u.state === "error" ? () => submit.mutate() : undefined}
                />
              ))
            : files.map((f) => (
                <p key={f.name} className="text-xs text-text">
                  {f.name} · {fmtSize(f.size)}
                </p>
              ))}
        </>
      )}
      {(a.link_fields ?? []).map((f) => (
        <label key={f.label} className="block text-xs text-text-muted">
          {f.label}
          {f.required ? " *" : ""}
          <input
            dir="ltr"
            value={links[f.label] ?? ""}
            onChange={(e) => setLinks({ ...links, [f.label]: e.target.value })}
            placeholder="https://"
            className="mt-1 block min-h-10 w-full rounded-md border border-border bg-surface px-3 text-sm"
          />
        </label>
      ))}
      <label className="block text-xs text-text-muted">
        {types.includes("text") ? "الإجابة / ملاحظة" : "ملاحظة للأستاذ (اختياري)"}
        <textarea
          dir="auto"
          value={content}
          onChange={(e) => setContent(e.target.value)}
          className="mt-1 block min-h-24 w-full rounded-md border border-border bg-surface p-2 text-sm"
        />
      </label>
      {written && stored && (
        <p className="text-xs text-text-muted">
          ما كتبته محفوظ على هذا الجهاز حتى تسلّمه
          {files.length ? "، والملفات تُختار من جديد إن غادرت" : ""}.
        </p>
      )}
      {/* A file's failure is said on its own line above; this is for the rest. */}
      {submit.isError && !uploads.some((u) => u.state === "error") && (
        <Notice>{problemMessage(submit.error)}</Notice>
      )}
      <Button
        className="w-full"
        disabled={submit.isPending || (!files.length && !written)}
        onClick={() => submit.mutate()}
      >
        {submit.isPending
          ? uploads.some((u) => u.state === "uploading")
            ? "جارٍ رفع الملفات…"
            : "جارٍ الإرسال…"
          : "إرسال التسليم"}
      </Button>
      <p className="text-center text-xs text-text-muted">يُحفظ كل إصدار.</p>
    </Card>
  );
}

function Submissions({ id, max, deletes }: { id: string; max: string; deletes: boolean }) {
  const confirm = useConfirm();
  const client = useQueryClient();
  // One student's submission (owner, 2026-11-16): the course's teacher, or whoever deletes
  // coursework there. The student may then submit again.
  const remove = useMutation({
    mutationFn: async (publicId: string) => {
      const { error, response } = await api.DELETE("/api/v1/submissions/{public_id}", {
        params: { path: { public_id: publicId } },
      });
      if (!response.ok) throw error;
    },
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["assignment", id] });
    },
  });
  const list = useQuery({
    queryKey: ["assignment", id, "submissions"],
    queryFn: async () =>
      everyPage((page) =>
        api.GET("/api/v1/assignments/{public_id}/submissions", {
          params: { path: { public_id: id }, query: { ...ALL, page } },
        }),
      ),
  });
  const rows = list.data ?? [];
  const waiting = rows.filter((r) => r.grade?.status !== "approved").length;
  return (
    <>
      <p className="mb-3 text-sm text-text-muted">
        {count(rows.length, N.submission)} · {waiting.toLocaleString("ar-u-nu-latn")} بانتظار
        التصحيح
      </p>
      {remove.isError && (
        <div className="mb-3">
          <Notice>{problemMessage(remove.error)}</Notice>
        </div>
      )}
      <Card className="divide-y divide-border-soft">
        {rows.map((r) => (
          <div key={r.public_id} className="flex items-center" data-submission>
            <Link
              to={`/submissions/${r.public_id}`}
              className="flex min-w-0 flex-1 items-center gap-3 px-4 py-3 hover:bg-surface-alt"
            >
              <span className="min-w-0 flex-1">
                <span className="block truncate font-semibold text-text">
                  {r.student.full_name_ar}
                </span>
                <span className="text-xs text-text-muted">
                  <bdi>{r.student.university_number}</bdi> ·{" "}
                  {when(r.current_version?.submitted_at ?? r.first_submitted_at)}
                  {r.is_late ? " · متأخر" : ""} · إصدار{" "}
                  {r.versions_count.toLocaleString("ar-u-nu-latn")}
                </span>
              </span>
              {r.grade?.status === "approved" ? (
                <b className="text-sm text-success-strong">
                  {Number(r.grade.final_score).toLocaleString("ar-u-nu-latn")}/
                  {Number(max).toLocaleString("ar-u-nu-latn")}
                </b>
              ) : r.grade ? (
                <StatusBadge status="suggested" label="مقترح" />
              ) : (
                <StatusBadge status="pending" label="للتصحيح" />
              )}
            </Link>
            {deletes && (
              <button
                type="button"
                aria-label={`حذف تسليم ${r.student.full_name_ar}`}
                disabled={remove.isPending}
                onClick={async () => {
                  if (
                    await confirm({
                      title: `حذف تسليم ${r.student.full_name_ar}؟`,
                      body: "تُحذف كل إصداراته ودرجته وملفاته، ويستطيع الطالب أن يسلّم من جديد ما دام الواجب مفتوحًا. يبقى في سجل العمليات أنه سلّم ودرجته.",
                      confirm: "حذف التسليم",
                    })
                  )
                    remove.mutate(r.public_id);
                }}
                className="me-2 grid size-11 shrink-0 place-items-center rounded-full text-text-muted hover:bg-surface-alt hover:text-danger-strong"
              >
                <Trash2 size={16} aria-hidden />
              </button>
            )}
          </div>
        ))}
        {!rows.length && (
          <WhenEmpty of={list}>
            <p className="px-4 py-4 text-sm text-text-muted">لا تسليمات بعد.</p>
          </WhenEmpty>
        )}
      </Card>
    </>
  );
}
