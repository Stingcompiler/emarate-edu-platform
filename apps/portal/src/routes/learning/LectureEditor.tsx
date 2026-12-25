import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileText, Link2, Trash2, Video } from "lucide-react";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router";

import { PortalShell } from "../../components/PortalShell";
import {
  Button,
  Card,
  Chip,
  Notice,
  SectionLabel,
  StatusBadge,
  problemMessage,
} from "../../components/ui";
import { api, ok } from "../../lib/api";
import { useUnsavedChanges } from "../../lib/useUnsavedChanges";
import { fmtSize, useLectures, useCourse } from "../../lib/learning";
import { tusUpload } from "../../lib/tus";
import { formData, postWithProgress } from "../../lib/upload";
import { type Upload as UploadItem, UploadStatus } from "../../components/UploadStatus";
import { useConfirm } from "../../components/Confirm";
import { CoursePick } from "../../components/CoursePick";

type Kind = "file" | "link" | "video";
/** A resource of a lecture that is not saved yet: it goes up with the lecture. */
type Draft = { key: number; kind: Kind; title: string; file?: File; url?: string };
type Sending = (loaded: number, total: number) => void;

/** One resource onto a saved lecture: the file or the recording goes up first. */
async function sendResource(
  lecture: { public_id: string; title: string; offering: number },
  draft: Omit<Draft, "key">,
  order: number,
  sending: Sending,
) {
  const { file } = draft;
  const body: { kind: Kind; title: string; file?: string; video?: string; url?: string } = {
    kind: draft.kind,
    title: draft.title,
  };
  if (draft.kind === "link") body.url = draft.url;
  else if (draft.kind === "file" && file) {
    const data = await postWithProgress<{ public_id: string }>(
      "/api/v1/files",
      formData({ file, purpose: "lecture", offering: String(lecture.offering) }),
      (p) => sending(p.loaded, p.total),
    );
    body.file = data.public_id;
  } else if (file) {
    const { data, error } = await api.POST("/api/v1/videos/upload-ticket", {
      body: { offering: lecture.offering, title: lecture.title, size: file.size },
    });
    if (!data) throw error;
    const ticket = data.ticket as {
      mode: string;
      endpoint?: string;
      headers?: Record<string, string>;
    };
    if (ticket.mode === "tus") {
      await tusUpload(
        file,
        { endpoint: ticket.endpoint!, headers: ticket.headers ?? {} },
        { title: lecture.title, onProgress: (f) => sending(f * file.size, file.size) },
      );
    } else {
      await postWithProgress(
        `/api/v1/videos/${data.video.public_id}/upload`,
        formData({ file }),
        (p) => sending(p.loaded, p.total),
      );
    }
    body.video = data.video.public_id;
  }
  const { data, error } = await api.POST("/api/v1/lectures/{public_id}/resources", {
    params: { path: { public_id: lecture.public_id } },
    body: { ...body, order },
  });
  if (!data) throw error;
}

/** Board: TeacherLectureNew (phone); desktop derived — form beside resources. `/lectures/new`
 *  (`?offering=` from a course's page) or `/lectures/:id/edit`. A new lecture takes its course,
 *  its details and its resources in one form, saved together (owner, 2026-12-25). */
export function LectureEditor() {
  const unsaved = useUnsavedChanges();
  const { id } = useParams();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const client = useQueryClient();
  const existing = useQuery({
    queryKey: ["lecture", id],
    enabled: !!id,
    queryFn: async () =>
      ok(await api.GET("/api/v1/lectures/{public_id}", { params: { path: { public_id: id! } } })) ??
      null,
  });
  const l = existing.data;
  const from = Number(params.get("offering")) || undefined;
  const [picked, setPicked] = useState(from);
  const offering = l?.offering ?? picked;
  const back = l?.offering ?? from;
  const course = useCourse(offering).data;
  const siblings = useLectures(offering);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [type, setType] = useState<"theory" | "lab">("theory");
  useEffect(() => {
    if (l) {
      setTitle(l.title_ar);
      setDescription(l.description ?? "");
      setType((l.type as "theory" | "lab") ?? "theory");
    }
  }, [l]);
  // A new lecture's resources wait here. If one fails, the lecture is already a draft: saving
  // again goes on from there, without a second lecture or the same file twice.
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [link, setLink] = useState(NO_LINK);
  const [upload, setUpload] = useState<UploadItem | null>(null);
  const made = useRef<{ publicId?: string; sent: number; keys: number }>({ sent: 0, keys: 0 });
  const [started, setStarted] = useState(false);
  const addDraft = (draft: Omit<Draft, "key">) => {
    const key = ++made.current.keys;
    setDrafts((all) => [...all, { ...draft, key }]);
    unsaved.changed();
  };
  const nextOrder = Math.max(0, ...(siblings.data ?? []).map((x) => x.order ?? 0)) + 1;
  const refresh = () => {
    void client.invalidateQueries({ queryKey: ["lecture", id] });
    void client.invalidateQueries({ queryKey: ["lectures"] });
  };
  const save = useMutation({
    mutationFn: async (publish: boolean) => {
      let publicId = id ?? made.current.publicId;
      if (!publicId) {
        const { data, error } = await api.POST("/api/v1/lectures", {
          body: { offering: offering!, title_ar: title, description, type, order: nextOrder },
        });
        if (!data) throw error;
        publicId = data.public_id;
        made.current.publicId = publicId;
        setStarted(true);
      } else {
        const { data, error } = await api.PATCH("/api/v1/lectures/{public_id}", {
          params: { path: { public_id: publicId } },
          body: { title_ar: title, description, type },
        });
        if (!data) throw error;
      }
      // A link typed but not added yet belongs to the lecture too.
      const waiting = linkReady(link)
        ? [...drafts, { key: ++made.current.keys, kind: "link" as const, ...link }]
        : drafts;
      if (waiting.length > drafts.length) {
        setDrafts(waiting);
        setLink(NO_LINK);
      }
      for (const draft of waiting) {
        if (draft.file) setUpload({ state: "uploading", name: draft.file!.name, progress: null });
        try {
          await sendResource(
            { public_id: publicId, title, offering: offering! },
            draft,
            made.current.sent + 1,
            (loaded, total) =>
              setUpload({
                state: "uploading",
                name: draft.file!.name,
                progress: { loaded, total },
              }),
          );
        } catch (error) {
          throw new ResourceFailed(draft.title, error);
        } finally {
          setUpload(null);
        }
        made.current.sent += 1;
        setDrafts((all) => all.filter((d) => d.key !== draft.key));
      }
      if (publish) {
        const { data, error } = await api.POST("/api/v1/lectures/{public_id}/publish", {
          params: { path: { public_id: publicId } },
        });
        if (!data) throw error;
      }
      return publicId;
    },
    onSuccess: (publicId) => {
      made.current = { sent: 0, keys: 0 };
      unsaved.saved();
      refresh();
      navigate(`/lectures/${publicId}/edit`, { replace: true });
    },
  });
  const unpublish = useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/v1/lectures/{public_id}/unpublish", {
        params: { path: { public_id: id! } },
      });
      if (!data) throw error;
    },
    onSuccess: refresh,
  });
  const missing = !offering
    ? "اختر المادة"
    : !title.trim()
      ? "اكتب عنوان المحاضرة"
      : !id && (link.title.trim() || link.url.trim()) && !linkReady(link)
        ? "أكمل الرابط: عنوانه، وعنوانًا يبدأ بـ https، أو امسحه"
        : undefined;
  return (
    <PortalShell
      title={l ? l.title_ar : "محاضرة جديدة"}
      subtitle={
        offering
          ? `${course?.name_ar ?? ""} · المحاضرة ${String(l?.order ?? nextOrder).padStart(2, "0")} · الفيديو يُرفع مباشرة إلى شبكة البث`
          : "المحاضرة ومواردها في نموذج واحد"
      }
      back={
        back
          ? { label: (back === offering && course?.name_ar) || "المادة", to: `/courses/${back}` }
          : { label: "المواد", to: "/courses" }
      }
    >
      <div className="contents" onInput={unsaved.onInput}>
        <div className="lg:grid lg:grid-cols-[minmax(0,1fr)_380px] lg:items-start lg:gap-6">
          <div className="space-y-4">
            <SectionLabel>الأساسيات</SectionLabel>
            <Card className="space-y-3 p-4">
              {!id && (
                <div className="text-sm font-semibold">
                  المادة
                  <CoursePick
                    value={offering}
                    onChange={(next) => {
                      setPicked(next);
                      unsaved.changed();
                    }}
                    // Saved as a draft already: a lecture does not move to another course.
                    disabled={started || save.isPending}
                    className="mt-1 block min-h-11 w-full rounded-md border border-border bg-surface px-3 font-normal"
                  />
                </div>
              )}
              <label className="block text-sm font-semibold">
                العنوان
                <input
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  className="mt-1 block min-h-11 w-full rounded-md border border-border bg-surface px-3 font-normal"
                />
              </label>
              <label className="block text-sm font-semibold">
                الوصف
                <textarea
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  className="mt-1 block min-h-28 w-full rounded-md border border-border bg-surface p-3 font-normal"
                />
              </label>
              <div className="flex flex-wrap gap-2">
                <Chip active={type === "theory"} onClick={() => setType("theory")}>
                  نظري
                </Chip>
                <Chip active={type === "lab"} onClick={() => setType("lab")}>
                  عملي
                </Chip>
              </div>
            </Card>
            {save.isError && (
              <Notice>
                {save.error instanceof ResourceFailed
                  ? `حُفظت المحاضرة مسودة، ولم يُضف «${save.error.title}»: ${problemMessage(save.error.reason)} احفظ مرة أخرى للمتابعة، أو أزله من الموارد.`
                  : problemMessage(save.error)}
              </Notice>
            )}
            <div className="flex flex-wrap items-center gap-2">
              {l && (
                <StatusBadge
                  status={l.is_published ? "published" : "draft"}
                  label={l.is_published ? "منشورة" : "مسودة"}
                />
              )}
              <Button
                variant="secondary"
                disabled={!!missing || save.isPending}
                onClick={() => save.mutate(false)}
              >
                حفظ كمسودة
              </Button>
              {!l?.is_published && (
                <Button
                  disabled={!!missing || save.isPending}
                  why={missing}
                  onClick={() => save.mutate(true)}
                >
                  نشر المحاضرة
                </Button>
              )}
              {l?.is_published && (
                <Button variant="secondary" onClick={() => unpublish.mutate()}>
                  إلغاء النشر
                </Button>
              )}
            </div>
            <p className="text-xs text-text-muted">
              النشر يرسل إشعارًا لطلاب المادة داخل التطبيق وPush.
            </p>
          </div>
          <aside className="mt-6 lg:mt-0">
            <SectionLabel>الموارد</SectionLabel>
            {l ? (
              <div data-saves-itself>
                <Resources lecture={l} onChange={refresh} />
              </div>
            ) : id ? null : (
              <ResourceForm
                items={drafts.map((d) => ({
                  key: d.key,
                  kind: d.kind,
                  title: d.title,
                  line: d.file ? (
                    `${fmtSize(d.file.size)} · يُرفع عند الحفظ${d.kind === "video" ? ` · ${d.file.name}` : ""}`
                  ) : (
                    <bdi>{d.url}</bdi>
                  ),
                  onRemove: () => setDrafts((all) => all.filter((x) => x.key !== d.key)),
                }))}
                empty="أضف الفيديو والملفات والروابط هنا، وتُحفظ مع المحاضرة."
                busy={save.isPending}
                link={link}
                onLink={setLink}
                onAddLink={() => {
                  addDraft({ kind: "link", ...link });
                  setLink(NO_LINK);
                }}
                onFile={(file) => addDraft({ kind: "file", title: file.name, file })}
                onVideo={(file) => addDraft({ kind: "video", title: "تسجيل المحاضرة", file })}
              >
                {upload && <UploadStatus upload={upload} />}
              </ResourceForm>
            )}
          </aside>
        </div>
      </div>
    </PortalShell>
  );
}

type L = NonNullable<Awaited<ReturnType<typeof loadLecture>>>;
async function loadLecture(id: string) {
  return ok(await api.GET("/api/v1/lectures/{public_id}", { params: { path: { public_id: id } } }));
}

const NO_LINK = { title: "", url: "" };
const linkReady = (link: typeof NO_LINK) =>
  !!link.title.trim() && /^https:\/\/\S+\.\S+/.test(link.url);

/** The lecture was saved, one of its resources was not. */
class ResourceFailed extends Error {
  constructor(
    readonly title: string,
    readonly reason: unknown,
  ) {
    super(title);
  }
}

/** A saved lecture's resources: each is added or removed at once. */
function Resources({ lecture, onChange }: { lecture: L; onChange: () => void }) {
  const confirm = useConfirm();
  const [link, setLink] = useState(NO_LINK);
  const [error, setError] = useState<unknown>(null);
  const [upload, setUpload] = useState<UploadItem | null>(null);
  const to = { public_id: lecture.public_id, title: lecture.title_ar, offering: lecture.offering };
  const add = async (draft: Omit<Draft, "key">, sending: Sending = () => {}) => {
    await sendResource(to, draft, lecture.resources.length + 1, sending);
    onChange();
  };
  const run = async (task: () => Promise<void>) => {
    setError(null);
    try {
      await task();
    } catch (e) {
      setError(e);
    }
  };
  // The file's upload as it goes, then its result (owner, 2026-10-30).
  const send = async (file: File, draft: Omit<Draft, "key">, done: string) => {
    const name = file.name;
    setError(null);
    setUpload({ state: "uploading", name, progress: null });
    try {
      await add({ ...draft, file }, (loaded, total) =>
        setUpload({ state: "uploading", name, progress: { loaded, total } }),
      );
      setUpload({ state: "done", name, message: done });
    } catch (e) {
      setUpload({ state: "error", name, message: problemMessage(e) });
    }
  };
  const remove = (resourceId: number) =>
    run(async () => {
      const { error, response } = await api.DELETE(
        "/api/v1/lectures/{public_id}/resources/{resource_id}",
        { params: { path: { public_id: lecture.public_id, resource_id: String(resourceId) } } },
      );
      if (!response.ok) throw error;
      onChange();
    });
  return (
    <ResourceForm
      items={lecture.resources.map((r) => ({
        key: r.id,
        kind: r.kind ?? "file",
        title: r.title,
        line:
          r.kind === "video" ? (
            r.video?.status === "ready" ? (
              "جاهز ✓"
            ) : (
              "قيد المعالجة"
            )
          ) : r.kind === "file" && r.file ? (
            `${fmtSize(r.file.size)} · رُفع ✓`
          ) : (
            <bdi>{r.url}</bdi>
          ),
        // Whoever may delete the lecture: not the TA, nor a supervisor.
        onRemove: lecture.can?.delete
          ? async () => {
              if (await confirm({ title: `حذف «${r.title}»؟`, confirm: "حذف المورد" }))
                void remove(r.id);
            }
          : undefined,
      }))}
      empty="لا موارد بعد."
      busy={upload?.state === "uploading"}
      link={link}
      onLink={setLink}
      onAddLink={() =>
        run(async () => {
          await add({ kind: "link", ...link });
          setLink(NO_LINK);
        })
      }
      onFile={(file) =>
        void send(file, { kind: "file", title: file.name }, "رُفع وأُضيف إلى المحاضرة")
      }
      onVideo={(file) =>
        void send(
          file,
          { kind: "video", title: "تسجيل المحاضرة" },
          "رُفع التسجيل — يظهر للطلاب بعد اكتمال معالجته",
        )
      }
    >
      {upload && (
        <UploadStatus
          upload={upload}
          onDismiss={upload.state !== "uploading" ? () => setUpload(null) : undefined}
        />
      )}
      {error ? <Notice>{problemMessage(error)}</Notice> : null}
    </ResourceForm>
  );
}

/** The resources' list and what adds to it, the same for a new lecture and a saved one. */
function ResourceForm({
  items,
  empty,
  busy,
  link,
  onLink,
  onAddLink,
  onFile,
  onVideo,
  children,
}: {
  items: {
    key: number;
    kind: string;
    title: string;
    line: ReactNode;
    onRemove?: () => void;
  }[];
  empty: string;
  busy: boolean;
  link: typeof NO_LINK;
  onLink: (link: typeof NO_LINK) => void;
  onAddLink: () => void;
  onFile: (file: File) => void;
  onVideo: (file: File) => void;
  /** The upload under way and what went wrong. */
  children?: ReactNode;
}) {
  const fileInput = useRef<HTMLInputElement>(null);
  const videoInput = useRef<HTMLInputElement>(null);
  return (
    <div className="space-y-3">
      <Card className="divide-y divide-border-soft">
        {items.map((r) => (
          <div key={r.key} className="flex items-center gap-3 px-4 py-3 text-sm">
            <span className="grid size-9 shrink-0 place-items-center text-primary">
              {r.kind === "video" ? (
                <Video size={16} aria-hidden />
              ) : r.kind === "link" ? (
                <Link2 size={16} aria-hidden />
              ) : (
                <FileText size={16} aria-hidden />
              )}
            </span>
            <span className="min-w-0 flex-1">
              <span className="block truncate font-semibold">{r.title}</span>
              <span className="block truncate text-xs text-text-muted">{r.line}</span>
            </span>
            {r.onRemove && (
              <button
                type="button"
                aria-label={`حذف ${r.title}`}
                disabled={busy}
                onClick={r.onRemove}
                className="tap-44 grid size-8 shrink-0 place-items-center text-danger-strong disabled:opacity-60"
              >
                <Trash2 size={15} aria-hidden />
              </button>
            )}
          </div>
        ))}
        {!items.length && <p className="px-4 py-3 text-sm text-text-muted">{empty}</p>}
      </Card>
      {children}
      <div className="flex flex-wrap gap-2">
        <Button
          size="sm"
          variant="secondary"
          disabled={busy}
          onClick={() => videoInput.current?.click()}
        >
          + فيديو
        </Button>
        <Button
          size="sm"
          variant="secondary"
          disabled={busy}
          onClick={() => fileInput.current?.click()}
        >
          + ملف
        </Button>
      </div>
      {/* Emptied after each pick, so the same file can be chosen again. */}
      <input
        ref={videoInput}
        type="file"
        accept="video/*"
        aria-label="فيديو المحاضرة"
        hidden
        onChange={(e) => {
          if (e.target.files?.[0]) onVideo(e.target.files[0]);
          e.target.value = "";
        }}
      />
      <input
        ref={fileInput}
        type="file"
        aria-label="ملف المحاضرة"
        hidden
        onChange={(e) => {
          if (e.target.files?.[0]) onFile(e.target.files[0]);
          e.target.value = "";
        }}
      />
      <Card className="space-y-2 p-3">
        <input
          value={link.title}
          onChange={(e) => onLink({ ...link, title: e.target.value })}
          placeholder="عنوان الرابط"
          aria-label="عنوان الرابط"
          disabled={busy}
          className="block min-h-10 w-full rounded-md border border-border bg-surface px-3 text-sm"
        />
        <input
          dir="ltr"
          value={link.url}
          onChange={(e) => onLink({ ...link, url: e.target.value })}
          placeholder="https://"
          aria-label="الرابط"
          disabled={busy}
          className="block min-h-10 w-full rounded-md border border-border bg-surface px-3 text-sm"
        />
        <Button
          size="sm"
          variant="secondary"
          className="w-full"
          disabled={busy || !linkReady(link)}
          onClick={onAddLink}
        >
          + رابط
        </Button>
      </Card>
    </div>
  );
}
