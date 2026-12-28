import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router";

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
import { api } from "../../lib/api";
import { CoursePick } from "../../components/CoursePick";
import { useUnsavedChanges } from "../../lib/useUnsavedChanges";
import { readMeeting } from "../../lib/live";
import { ZONE_LABEL, dayOf, fromWall } from "../../lib/time";

/** Board: TeacherLiveNew (phone); desktop derived. The link is visible only to those in scope. */
export function LiveNew() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [offering, setOffering] = useState(Number(params.get("offering")) || undefined);
  const [title, setTitle] = useState("");
  const [provider, setProvider] = useState<"teams" | "meet" | "zoom" | "other">("teams");
  const [url, setUrl] = useState("");
  const [date, setDate] = useState(() => dayOf(Date.now() + 86_400_000));
  const [start, setStart] = useState("10:00");
  const [end, setEnd] = useState("11:00");
  const link = readMeeting(url);
  const unsaved = useUnsavedChanges();
  const save = useMutation({
    mutationFn: async () => {
      const at = (hhmm: string) => fromWall(`${date}T${hhmm}`);
      const { data, error } = await api.POST("/api/v1/live-sessions", {
        body: {
          scope: "offering",
          offering,
          title,
          provider: link.provider ?? provider,
          join_url: link.url,
          starts_at: at(start),
          ends_at: at(end),
        } as never,
      });
      if (!data) throw error;
    },
    onSuccess: () => {
      unsaved.saved();
      navigate("/live");
    },
  });
  const missing = !offering
    ? "اختر المادة"
    : !title || !url
      ? "العنوان والرابط مطلوبان"
      : link.problem
        ? link.problem
        : !date || !start || !end
          ? "أكمل تاريخ الجلسة ووقتها"
          : undefined;
  return (
    <PortalShell
      title="جلسة بث جديدة"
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
                حفظ الجلسة
              </Button>
            </div>
          }
        >
          <SectionLabel>الجلسة</SectionLabel>
          <Card>
            <Field label="العنوان" value={title} onChange={(e) => setTitle(e.target.value)} />
            <div className="px-4 py-3">
              <CoursePick
                value={offering}
                onChange={(next) => {
                  setOffering(next);
                  unsaved.changed();
                }}
              />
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
