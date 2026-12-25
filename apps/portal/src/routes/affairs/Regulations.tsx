import { useQuery } from "@tanstack/react-query";
import { Check, Plus, ScrollText } from "lucide-react";
import { Link } from "react-router";

import { PortalShell } from "../../components/PortalShell";
import {
  Button,
  Card,
  EmptyState,
  SectionLabel,
  SideFigures,
  SideNote,
  StatusBadge,
  STATUS_LABELS,
  WithSide,
} from "../../components/ui";
import { api, everyPage } from "../../lib/api";
import { useMe } from "../../lib/auth";
import { can } from "../../lib/nav";
import { count, N } from "../../lib/format";
import { ALL, Pager, useLocalPages } from "../../components/Pager";
import { WhenEmpty } from "../../components/WhenEmpty";
import { ZONE } from "../../lib/time";

const date = new Intl.DateTimeFormat("ar-u-nu-latn", {
  timeZone: ZONE,
  day: "numeric",
  month: "long",
  year: "numeric",
});

/** Board: StudentRegulations (phone). Staff see drafts and acknowledgement counts. Desktop: derived. */
export function Regulations() {
  const me = useMe();
  const staff = can(me.data, "regulations.manage");
  const list = useQuery({
    queryKey: ["regulations"],
    queryFn: async () =>
      everyPage((page) => api.GET("/api/v1/regulations", { params: { query: { ...ALL, page } } })),
  });
  // Only a student acknowledges; the rest of the staff reads.
  const student = !!me.data?.student;
  const items = list.data ?? [];
  const needed = items.filter((r) => r.requires_acknowledgement && r.acknowledged === false);
  const rest = items.filter((r) => !needed.includes(r));
  const paged = useLocalPages(rest);

  return (
    <PortalShell
      title="اللوائح والضوابط"
      subtitle={
        student || staff
          ? "من أمين شؤون الطلاب · الإقرار يُسجَّل باسمك ووقته"
          : "من أمين شؤون الطلاب"
      }
      titleAction={
        staff ? (
          <Link to="/regulations/new">
            <Button size="sm">
              <Plus size={16} aria-hidden />
              لائحة
            </Button>
          </Link>
        ) : undefined
      }
    >
      <WithSide
        side={
          <>
            <SideFigures
              rows={
                staff
                  ? [
                      ["كل اللوائح", items.length],
                      ["منشورة", items.filter((r) => r.status === "published").length],
                    ]
                  : student
                    ? [
                        ["تتطلب إقرارك", needed.length],
                        ["للاطلاع", rest.length],
                      ]
                    : [["للاطلاع", rest.length]]
              }
            />
            <SideNote title="الإقرار">
              {staff
                ? "اللائحة التي تتطلب إقرارًا تظهر للطالب أولًا حتى يقرّ بها، ويُسجَّل الإقرار باسمه ووقته."
                : student
                  ? "اقرأ اللائحة ثم أقرّ بها؛ يُسجَّل إقرارك باسمك ووقته، ويبقى النص متاحًا لك دائمًا."
                  : "اللوائح المنشورة للاطلاع. الإقرار بها على الطلاب وحدهم."}
            </SideNote>
          </>
        }
      >
        {!items.length && (
          <Card>
            <WhenEmpty of={list}>
              <EmptyState icon={<ScrollText size={24} aria-hidden />} title="لا لوائح منشورة" />
            </WhenEmpty>
          </Card>
        )}
        {needed.length > 0 && (
          <>
            <SectionLabel>تتطلب إقرارك</SectionLabel>
            <Card className="divide-y divide-border-soft">
              {needed.map((r) => (
                <Link
                  key={r.public_id}
                  to={`/regulations/${r.public_id}`}
                  className="flex items-center gap-3 px-4 py-3 hover:bg-surface-alt"
                >
                  <Version v={r.version} />
                  <span className="min-w-0 flex-1">
                    <span className="block text-sm font-semibold text-text">{r.title}</span>
                    {r.effective_from && (
                      <span className="text-xs text-text-muted">
                        سارية من {date.format(new Date(r.effective_from))}
                      </span>
                    )}
                  </span>
                  <Button size="sm">اقرأ وأقرّ</Button>
                </Link>
              ))}
            </Card>
          </>
        )}
        {rest.length > 0 && (
          <>
            <SectionLabel>{staff ? "كل اللوائح" : "للاطلاع"}</SectionLabel>
            <Card className="divide-y divide-border-soft">
              {paged.shown.map((r) => (
                <Link
                  key={r.public_id}
                  to={`/regulations/${r.public_id}`}
                  className="flex items-center gap-3 px-4 py-3 hover:bg-surface-alt"
                >
                  <Version v={r.version} />
                  <span className="min-w-0 flex-1">
                    <span className="block text-sm font-semibold text-text">{r.title}</span>
                    <span className="text-xs text-text-muted">
                      {staff && r.acknowledgements_count !== null && r.requires_acknowledgement
                        ? `${count(r.acknowledgements_count, N.acknowledgement)}`
                        : r.file_detail
                          ? "PDF"
                          : "نص"}
                    </span>
                  </span>
                  {r.acknowledged ? (
                    <Check size={20} className="text-success" aria-label="أقررت بها" />
                  ) : (
                    staff && (
                      <StatusBadge status={r.status} label={STATUS_LABELS[r.status] ?? r.status} />
                    )
                  )}
                </Link>
              ))}
            </Card>
          </>
        )}
        <Pager page={paged.page} count={paged.count} onPage={paged.setPage} />
      </WithSide>
    </PortalShell>
  );
}

function Version({ v }: { v: string }) {
  return (
    <span className="grid size-11 shrink-0 place-items-center rounded-lg bg-surface-alt text-center leading-tight">
      <span className="text-[11px] text-text-muted">v</span>
      <span className="text-sm font-bold text-text">{v}</span>
    </span>
  );
}
