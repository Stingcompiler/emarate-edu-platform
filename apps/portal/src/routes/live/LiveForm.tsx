import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router";

import { PortalShell } from "../../components/PortalShell";
import {
  Button,
  Card,
  Chip,
  Field,
  Notice,
  SectionLabel,
  problemMessage,
  WithSide,
} from "../../components/ui";
import { DateField } from "../../components/DateField";
import { api, ok } from "../../lib/api";
import { CoursePick } from "../../components/CoursePick";
import { useUnsavedChanges } from "../../lib/useUnsavedChanges";
import { type Provider, type Session, readMeeting } from "../../lib/live";
import { ZONE_LABEL, dayOf, fromWall, toWall } from "../../lib/time";

/** A session put right after it was made: its link, its time or its title (owner, 2026-12-28). */
export function LiveEdit() {
  const { id = "" } = useParams();
  const session = useQuery({
    queryKey: ["live", "one", id],
    queryFn: async () =>
      ok(
        await api.GET("/api/v1/live-sessions/{public_id}", {
          params: { path: { public_id: id } },
        }),
      ) ?? null,
    // The form is filled once: a later answer must not replace what is being typed.
    staleTime: Infinity,
    gcTime: 0,
  });
  if (session.data?.can_edit) return <LiveForm session={session.data} />;
  return (
    <PortalShell title="تعديل الجلسة" back={{ label: "البث", to: "/live" }}>
      {session.isError ? (
        <Notice>{problemMessage(session.error)}</Notice>
      ) : (
        session.data && (
          <Notice>
            {session.data.status === "cancelled"
              ? "أُلغيت هذه الجلسة، فلا تُعدَّل."
              : "لا يمكنك تعديل هذه الجلسة."}
          </Notice>
        )
      )}
    </PortalShell>
  );
}

export function LiveNew() {
  return <LiveForm />;
}

/** Board: TeacherLiveNew (phone); desktop derived. The link is visible only to those in scope. */
function LiveForm({ session }: { session?: Session }) {
  const client = useQueryClient();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [offering, setOffering] = useState(
    session ? (session.offering ?? undefined) : Number(params.get("offering")) || undefined,
  );
  const [title, setTitle] = useState(session?.title ?? "");
  const [provider, setProvider] = useState<Provider>(session?.provider ?? "teams");
  const [url, setUrl] = useState(session?.open_url ?? "");
  const [date, setDate] = useState(() => dayOf(session?.starts_at ?? Date.now() + 86_400_000));
  const [start, setStart] = useState(session ? toWall(session.starts_at).slice(11, 16) : "10:00");
  const [end, setEnd] = useState(session ? toWall(session.ends_at).slice(11, 16) : "11:00");
  const link = readMeeting(url);
  const unsaved = useUnsavedChanges();
  const save = useMutation({
    mutationFn: async () => {
      const at = (hhmm: string) => fromWall(`${date}T${hhmm}`);
      const body = {
        title,
        provider: link.provider ?? provider,
        join_url: link.url,
        starts_at: at(start),
        ends_at: at(end),
      };
      const { data, error } = session
        ? await api.PATCH("/api/v1/live-sessions/{public_id}", {
            params: { path: { public_id: session.public_id } },
            body,
          })
        : await api.POST("/api/v1/live-sessions", {
            body: { scope: "offering", offering, ...body } as never,
          });
      if (!data) throw error;
    },
    onSuccess: () => {
      unsaved.saved();
      void client.invalidateQueries({ queryKey: ["live"] });
      navigate("/live");
    },
  });
  const missing =
    !session && !offering
      ? "اختر المادة"
      : !title || !url
        ? "العنوان والرابط مطلوبان"
        : link.problem
          ? link.problem
          : !date || !start || !end
            ? "أكمل تاريخ الجلسة ووقتها"
            : end <= start
              ? "وقت النهاية يأتي بعد وقت البداية"
              : undefined;
  return (
    <PortalShell
      title={session ? "تعديل الجلسة" : "جلسة بث جديدة"}
      subtitle="الرابط من المزوّد الخارجي — لا يراه إلا المسجلون في النطاق"
      back={{ label: "البث", to: "/live" }}
    >
      <div className="contents" onInput={unsaved.onInput}>
        {/* Desktop: the session and its link; the time and saving beside. */}
        <WithSide
          side={
            <div>
              <SectionLabel>الموعد ({ZONE_LABEL})</SectionLabel>
              <Card>
                <DateField row label="التاريخ" value={date} onChange={(v) => setDate(v)} />
                <DateField row kind="time" label="من" value={start} onChange={(v) => setStart(v)} />
                <DateField row kind="time" label="إلى" value={end} onChange={(v) => setEnd(v)} />
              </Card>
              <p className="mt-3 px-1 text-xs text-text-muted">
                يُذكَّر الطلاب قبل 30 دقيقة، ويُفتح الرابط لهم قبل البدء بـ 15 دقيقة.
                {session && " إن غيّرت الموعد وصلهم إشعار به."}
              </p>
              {save.isError && (
                <div className="mt-3">
                  <Notice>{problemMessage(save.error)}</Notice>
                </div>
              )}
              <Button
                className="mt-4 w-full"
                onClick={() => save.mutate()}
                disabled={!!missing || save.isPending}
                why={missing}
              >
                {session ? "حفظ التعديل" : "حفظ الجلسة"}
              </Button>
            </div>
          }
        >
          <SectionLabel>الجلسة</SectionLabel>
          <Card>
            <Field label="العنوان" value={title} onChange={(e) => setTitle(e.target.value)} />
            <div className="px-4 py-3">
              {session ? (
                // A session stays with its students; another course is another session.
                <>
                  <span className="block text-xs text-text-muted">
                    {session.course_name ? "المادة" : "البرنامج"}
                  </span>
                  <span className="mt-1 block text-base text-text">
                    {session.course_name
                      ? `${session.course_code} — ${session.course_name}`
                      : `${session.program_name} — المستوى ${session.level}`}
                  </span>
                </>
              ) : (
                <CoursePick
                  value={offering}
                  onChange={(next) => {
                    setOffering(next);
                    unsaved.changed();
                  }}
                />
              )}
            </div>
          </Card>
          <SectionLabel>المزوّد</SectionLabel>
          <div className="flex flex-wrap gap-2">
            {(["teams", "meet", "zoom", "other"] as const).map((p) => (
              <Chip
                key={p}
                active={(link.provider ?? provider) === p}
                onClick={() => setProvider(p)}
              >
                {{ teams: "Teams", meet: "Meet", zoom: "Zoom", other: "آخر" }[p]}
              </Chip>
            ))}
          </div>
          <Card className="mt-3">
            <Field
              label="رابط الاجتماع"
              dir="ltr"
              placeholder="https://"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
            />
            <p className="px-4 pb-3 text-xs text-text-muted">
              {url && link.problem
                ? link.problem
                : "الصق رابط الاجتماع أو الدعوة كاملة. زر الانضمام يفتحه مباشرة."}
            </p>
          </Card>
        </WithSide>
      </div>
    </PortalShell>
  );
}
