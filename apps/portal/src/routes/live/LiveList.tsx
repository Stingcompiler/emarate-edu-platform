import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus, Radio } from "lucide-react";
import { Link } from "react-router";

import { PortalShell } from "../../components/PortalShell";
import {
  Button,
  Card,
  EmptyState,
  Notice,
  SectionLabel,
  SideFigures,
  SideNote,
  StatusBadge,
  WithSide,
  problemMessage,
} from "../../components/ui";
import { PROVIDER, type Session, isLive, joinLabel, useLiveSessions } from "../../lib/live";
import { teaching } from "../../lib/access";
import { useMe } from "../../lib/auth";
import { DAY_LABELS } from "../../lib/format";
import { useConfirm } from "../../components/Confirm";
import { api } from "../../lib/api";
import { WhenEmpty } from "../../components/WhenEmpty";
import { ZONE, dayOf, yourTime } from "../../lib/time";

const time = new Intl.DateTimeFormat("ar-u-nu-latn", {
  timeZone: ZONE,
  hour: "numeric",
  minute: "2-digit",
});
const day = new Intl.DateTimeFormat("ar-u-nu-latn", { timeZone: ZONE, weekday: "long" });

/** Boards: StudentLive (phone), DesktopDeptLive (desktop). Links open in the provider's app. */
export function LiveList() {
  const me = useMe();
  const sessions = useLiveSessions();
  const { now } = sessions;
  const rows = (sessions.data ?? []).filter((s) => new Date(s.ends_at).getTime() > now - 3_600_000);
  const client = useQueryClient();
  const confirm = useConfirm();
  const cancel = useMutation({
    mutationFn: async (s: Session) => {
      const { data, error } = await api.POST("/api/v1/live-sessions/{public_id}/cancel", {
        params: { path: { public_id: s.public_id } },
      });
      if (!data) throw error;
    },
    onSettled: () => client.invalidateQueries({ queryKey: ["live"] }),
  });
  const askCancel = async (s: Session) => {
    const sure = await confirm({
      title: `إلغاء جلسة «${s.title}»؟`,
      body: "يصل الطلاب إشعار بالإلغاء ويُغلق الرابط. لا يمكن التراجع، ولموعد آخر استخدم «تعديل».",
      confirm: "إلغاء الجلسة",
      cancel: "رجوع",
    });
    if (sure) cancel.mutate(s);
  };
  const actions = (s: Session) =>
    s.can_edit && Date.parse(s.ends_at) > now ? (
      <span className="mt-1 flex gap-5 text-sm font-semibold">
        <Link
          to={`/live/${s.public_id}/edit`}
          aria-label={`تعديل جلسة ${s.title}`}
          className="tap-44 text-primary"
        >
          تعديل
        </Link>
        <button
          type="button"
          aria-label={`إلغاء جلسة ${s.title}`}
          className="tap-44 text-danger-strong disabled:opacity-60"
          disabled={cancel.isPending}
          onClick={() => void askCancel(s)}
        >
          إلغاء
        </button>
      </span>
    ) : null;
  const live = rows.filter((s) => isLive(s, now));
  const upcoming = rows.filter((s) => !live.includes(s));
  const groups = new Map<string, Session[]>();
  for (const s of upcoming) {
    const g =
      new Date(s.starts_at).getTime() > now
        ? dayOf(s.starts_at) === dayOf(now)
          ? "today"
          : "week"
        : "today";
    groups.set(g, [...(groups.get(g) ?? []), s]);
  }

  return (
    <PortalShell
      title="البث المباشر"
      subtitle="الروابط تُفتح في تطبيق المزوّد ولا تظهر إلا للمسجلين"
      titleAction={
        me.data && teaching(me.data) ? (
          <Link to="/live/new">
            <Button size="sm">
              <Plus size={16} aria-hidden />
              جلسة
            </Button>
          </Link>
        ) : undefined
      }
    >
      <WithSide
        side={
          <>
            <SideFigures
              rows={[
                ["جارٍ الآن", live.length],
                [
                  "قادمة",
                  rows.filter((s) => s.status !== "cancelled" && Date.parse(s.starts_at) > now)
                    .length,
                ],
              ]}
            />
            <SideNote title="الانضمام">
              يُفتح الرابط في تطبيق المزوّد (Teams أو Zoom أو Meet). لا يظهر الرابط إلا للمسجلين في
              المادة أو البرنامج، ويُفتح لهم قبل البدء بربع ساعة.
            </SideNote>
          </>
        }
      >
        {cancel.isError && (
          <div className="mb-4">
            <Notice>{problemMessage(cancel.error)}</Notice>
          </div>
        )}
        {!rows.length && (
          <Card>
            <WhenEmpty of={sessions}>
              <EmptyState icon={<Radio size={24} aria-hidden />} title="لا جلسات قادمة" />
            </WhenEmpty>
          </Card>
        )}
        {live.map((s) => (
          <Card key={s.public_id} className="mb-4 border-accent-200 bg-accent-soft p-4">
            <p className="text-xs font-semibold text-accent">● جارٍ الآن</p>
            <p className="mt-1 text-lg font-bold text-text">
              {s.course_name ? `${s.course_name} — ` : ""}
              {s.title}
            </p>
            <p className="text-sm text-text-muted">
              {s.host_name} · {PROVIDER[s.provider]} · بدأ{" "}
              {[time.format(new Date(s.starts_at)), yourTime(s.starts_at)]
                .filter(Boolean)
                .join(" · ")}
            </p>
            {s.open_url && (
              <a
                href={s.open_url}
                target="_blank"
                rel="noopener noreferrer"
                className="mt-3 inline-flex min-h-11 w-full items-center justify-center rounded-md bg-accent px-4 text-sm font-semibold text-on-primary transition-colors hover:bg-accent-hover sm:w-auto"
              >
                {joinLabel(s)}
              </a>
            )}
            {actions(s)}
          </Card>
        ))}
        {[...groups.entries()].map(([g, list]) => (
          <section key={g}>
            <SectionLabel>{g === "today" ? DAY_LABELS.today : "القادمة"}</SectionLabel>
            <Card className="divide-y divide-border-soft">
              {list.map((s) => (
                <div key={s.public_id} className="flex items-center gap-3 px-4 py-3">
                  <span className="w-16 shrink-0 text-center">
                    <span className="block text-sm font-bold text-text">
                      {time.format(new Date(s.starts_at))}
                    </span>
                    <span className="block text-xs text-text-muted">
                      {day.format(new Date(s.starts_at))}
                    </span>
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-semibold text-text">
                      {s.course_code ? `${s.course_code} · ` : ""}
                      {s.title}
                    </span>
                    {yourTime(s.starts_at) && (
                      <span className="block text-xs font-semibold text-text">
                        {yourTime(s.starts_at)}
                      </span>
                    )}
                    <span className="text-xs text-text-muted">
                      {PROVIDER[s.provider]} · {s.host_name}
                      {s.program_name ? ` · ${s.program_name} — المستوى ${s.level}` : ""}
                    </span>
                    {actions(s)}
                  </span>
                  {s.status === "cancelled" ? (
                    <StatusBadge status="rejected" label="ملغاة" />
                  ) : s.open_url ? (
                    <a
                      href={s.open_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex min-h-11 shrink-0 items-center justify-center rounded-md border border-border bg-surface px-4 text-sm font-semibold text-text transition-colors hover:bg-surface-alt lg:min-h-9 lg:px-3"
                    >
                      {Date.parse(s.opens_at) <= now ? "انضمام" : "الرابط"}
                    </a>
                  ) : s.can_join && Date.parse(s.opens_at) > now ? (
                    <span className="shrink-0 text-center text-xs text-text-muted">
                      يُفتح الرابط
                      <span className="block">{time.format(new Date(s.opens_at))}</span>
                    </span>
                  ) : null}
                </div>
              ))}
            </Card>
          </section>
        ))}
      </WithSide>
    </PortalShell>
  );
}
