import type { Schemas } from "@ecst/api";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Award, BellOff, BookOpen, Briefcase, Megaphone, Server, UserCheck } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";

import { PortalShell, useUnreadCount } from "../components/PortalShell";
import {
  FilterBar,
  Button,
  Card,
  Chip,
  EmptyState,
  SideFigures,
  SideNote,
  WithSide,
  Skeleton,
} from "../components/ui";
import { api } from "../lib/api";
import { hasRole, useMe } from "../lib/auth";
import { DAY_LABELS, type DayGroup, dayGroup, when } from "../lib/format";
import { isBuiltPath } from "../lib/links";
import { canCompose } from "../lib/nav";
import { SentNotifications } from "./SentNotifications";
import { WhenEmpty } from "../components/WhenEmpty";

type Item = Schemas["InboxItem"];
type Filter = "all" | "unread" | "course" | "college" | "results" | "ops" | "sent";

const FILTERS: { key: Filter; label: string }[] = [
  { key: "all", label: "الكل" },
  { key: "unread", label: "غير مقروء" },
  { key: "course", label: "المواد" },
  { key: "college", label: "الكلية" },
  { key: "results", label: "النتائج" },
];

const CATEGORY = {
  course: { icon: BookOpen, className: "bg-primary-soft text-primary-700" },
  college: { icon: Megaphone, className: "bg-info-soft text-info-strong" },
  results: { icon: Award, className: "bg-success-soft text-success-strong" },
  account: { icon: UserCheck, className: "bg-neutral-soft text-neutral-strong" },
  hr: { icon: Briefcase, className: "bg-warning-soft text-warning-strong" },
  // Alerts about the platform itself: only a system admin ever receives them.
  ops: { icon: Server, className: "bg-neutral-soft text-neutral-strong" },
} as const;

/**
 * Board: StudentNotifications / TeacherNotifications / AdminNotifications (phone).
 * Desktop: no board — the same list in the desktop shell, one readable column
 * (docs/06 §9).
 */
export function Notifications() {
  const me = useMe();
  const isAdmin = hasRole(me.data, "system_admin", "system_supervisor");
  const [params] = useSearchParams();
  // «المرسلة» for anyone who can send, or who ever sent one (owner, 2026-11-05).
  const sentAny = useQuery({
    queryKey: ["notifications", "sent", "any"],
    queryFn: async () =>
      ((
        await api.GET("/api/v1/notifications/sent", {
          params: { query: { page_size: 1 } as never },
        })
      ).data?.count ?? 0) > 0,
  });
  const sender = canCompose(me.data) || !!sentAny.data;
  // «المرسلة» (owner, 2026-11-05): what one sent, kept; ?tab=sent from a deletion decision.
  const [filter, setFilter] = useState<Filter>(params.get("tab") === "sent" ? "sent" : "all");
  const client = useQueryClient();
  const navigate = useNavigate();
  const unread = useUnreadCount();

  const list = useInfiniteQuery({
    queryKey: ["notifications", "list", filter],
    enabled: filter !== "sent",
    initialPageParam: 1,
    queryFn: async ({ pageParam }) => {
      const query: Record<string, string | number | boolean> = { page: pageParam };
      if (filter === "unread") query.read_at__isnull = true;
      else if (filter !== "all") query.notification__category = filter;
      const { data } = await api.GET("/api/v1/notifications", { params: { query } });
      if (!data) throw new Error("load failed");
      return data;
    },
    getNextPageParam: (last, pages) => (last.next ? pages.length + 1 : undefined),
  });

  const markRead = useMutation({
    mutationFn: async (id: number) => {
      await api.POST("/api/v1/notifications/{id}/read", { params: { path: { id } } });
    },
    onSettled: () => client.invalidateQueries({ queryKey: ["notifications"] }),
  });

  const markAll = useMutation({
    mutationFn: async () => {
      await api.POST("/api/v1/notifications/read-all");
    },
    onSettled: () => client.invalidateQueries({ queryKey: ["notifications"] }),
  });

  const items = list.data?.pages.flatMap((page) => page.results) ?? [];
  const groups = groupByDay(items);
  const unreadCount = unread.data?.count ?? 0;

  function open(item: Item) {
    if (!item.read_at) markRead.mutate(item.id);
    const url = item.action_url;
    if (url.startsWith("https://")) window.open(url, "_blank", "noopener");
    else if (url && isBuiltPath(url)) navigate(url);
  }

  const markAllButton = (
    <button
      type="button"
      onClick={() => markAll.mutate()}
      disabled={!unreadCount || markAll.isPending}
      className="min-h-11 text-sm font-semibold text-primary disabled:opacity-50"
    >
      تحديد الكل مقروءًا
    </button>
  );

  return (
    <PortalShell title="الإشعارات" titleAction={markAllButton}>
      <WithSide
        side={
          <>
            <SideFigures rows={[["غير مقروءة", unreadCount.toLocaleString("ar-u-nu-latn")]]} />
            <SideNote title="تصلك بالطريقة التي تختارها">
              لكل فئة قنواتها: داخل التطبيق، وعلى الهاتف، وبالبريد.{" "}
              <Link to="/settings" className="tap-44 font-semibold text-primary">
                الإعدادات
              </Link>
            </SideNote>
          </>
        }
      >
        <FilterBar>
          <div
            className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 lg:mx-0 lg:px-0"
            role="toolbar"
            aria-label="تصفية"
          >
            {[
              ...FILTERS,
              ...(isAdmin ? [{ key: "ops" as const, label: "تشغيل" }] : []),
              ...(sender ? [{ key: "sent" as const, label: "المرسلة" }] : []),
            ].map(({ key, label }) => (
              <Chip key={key} active={filter === key} onClick={() => setFilter(key)}>
                {label}
                {key === "unread" && unreadCount > 0 && (
                  <span>{unreadCount.toLocaleString("ar-u-nu-latn")}</span>
                )}
              </Chip>
            ))}
          </div>
        </FilterBar>

        {filter === "sent" ? (
          <SentNotifications />
        ) : list.isLoading ? (
          <ListSkeleton />
        ) : items.length === 0 ? (
          <WhenEmpty of={list}>
            <EmptyState icon={<BellOff size={24} aria-hidden />} title="لا إشعارات هنا">
              {filter === "unread" ? "قرأت كل شيء." : "ستظهر هنا إشعارات موادك والكلية والنتائج."}
            </EmptyState>
          </WhenEmpty>
        ) : (
          groups.map(([group, rows]) => (
            <section key={group} aria-labelledby={`g-${group}`}>
              <h2
                id={`g-${group}`}
                className="mb-2 mt-5 px-1 text-xs font-semibold text-text-muted"
              >
                {DAY_LABELS[group]}
              </h2>
              <Card className="motion-stagger divide-y divide-border-soft overflow-hidden">
                {rows.map((item) => (
                  <NotificationRow key={item.id} item={item} onOpen={() => open(item)} />
                ))}
              </Card>
            </section>
          ))
        )}

        {list.hasNextPage && (
          <div className="mt-4 text-center">
            <Button
              variant="secondary"
              onClick={() => list.fetchNextPage()}
              disabled={list.isFetchingNextPage}
            >
              {list.isFetchingNextPage ? "جارٍ التحميل…" : "عرض الأقدم"}
            </Button>
          </div>
        )}
      </WithSide>
    </PortalShell>
  );
}

function NotificationRow({ item, onOpen }: { item: Item; onOpen: () => void }) {
  const style = CATEGORY[item.category as keyof typeof CATEGORY] ?? CATEGORY.college;
  const Icon = style.icon;
  const unread = !item.read_at;
  return (
    <button
      type="button"
      onClick={onOpen}
      className="flex w-full items-start gap-3 px-4 py-3.5 text-start transition-colors hover:bg-surface-alt"
    >
      <span className={`grid size-10 shrink-0 place-items-center rounded-full ${style.className}`}>
        <Icon size={18} strokeWidth={1.75} aria-hidden />
      </span>
      <span className="min-w-0 flex-1">
        <span className="flex items-start justify-between gap-3">
          <span
            className={`min-w-0 break-words text-sm leading-snug text-text [overflow-wrap:anywhere] ${unread ? "font-bold" : "font-medium"}`}
          >
            {item.priority === "urgent" && (
              <span className="me-1.5 rounded-full bg-danger-soft px-2 py-0.5 text-[11px] font-semibold text-danger-strong">
                عاجل
              </span>
            )}
            {item.title}
          </span>
          <span className="flex shrink-0 items-center gap-1.5 text-xs text-text-muted">
            {when(item.created_at)}
            {unread && <span className="size-2 rounded-full bg-primary" aria-label="غير مقروء" />}
          </span>
        </span>
        {item.body && (
          <span className="mt-0.5 line-clamp-2 block text-sm leading-relaxed text-text-muted [overflow-wrap:anywhere]">
            {item.body}
          </span>
        )}
        {item.sender && <span className="mt-1 block text-xs text-text-muted">{item.sender}</span>}
      </span>
    </button>
  );
}

function groupByDay(items: Item[]): [DayGroup, Item[]][] {
  const order: DayGroup[] = ["today", "yesterday", "week", "older"];
  const map = new Map<DayGroup, Item[]>();
  for (const item of items) {
    const group = dayGroup(item.created_at);
    map.set(group, [...(map.get(group) ?? []), item]);
  }
  return order.filter((g) => map.has(g)).map((g) => [g, map.get(g)!]);
}

function ListSkeleton() {
  return (
    <Card className="mt-5 divide-y divide-border-soft">
      {[0, 1, 2].map((i) => (
        <div key={i} className="flex gap-3 px-4 py-4" aria-hidden>
          <Skeleton className="size-10 rounded-full" />
          <div className="flex-1 space-y-2">
            <Skeleton className="h-3.5 w-2/3 rounded-sm" />
            <Skeleton className="h-3 w-1/2 rounded-sm" />
          </div>
        </div>
      ))}
    </Card>
  );
}
