import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, Split } from "lucide-react";
import { Link } from "react-router";

import { api, everyPage, ok } from "../lib/api";
import { useMe } from "../lib/auth";
import { count, N } from "../lib/format";
import { can } from "../lib/nav";
import { ALL } from "./Pager";
import { Card } from "./ui";

/** Above a list of students, for whoever decides their tracks: how many wait for one (owner,
 * 2026-12-23). Shown only where a programme branches. */
export function TracksLink() {
  const me = useMe();
  const decides = can(me.data, "students.manage");
  const programs = useQuery({
    queryKey: ["programs", "all"],
    enabled: decides,
    queryFn: async () =>
      everyPage((page) => api.GET("/api/v1/programs", { params: { query: { ...ALL, page } } })),
  });
  const branching = (programs.data ?? []).some((p) => p.tracks.length > 0);
  const waiting = useQuery({
    queryKey: ["track-choices", "count"],
    enabled: branching,
    queryFn: async () =>
      ok(await api.GET("/api/v1/track-choices", { params: { query: { page_size: 1 } } }))?.count ??
      0,
  });
  if (!branching) return null;
  return (
    <Card className="mt-3">
      <Link
        to="/students/tracks"
        className="flex min-h-12 items-center gap-3 px-4 py-2 text-sm hover:bg-surface-alt"
      >
        <Split size={18} className="shrink-0 text-primary" aria-hidden />
        <span className="min-w-0 flex-1">
          <b className="font-semibold text-text">اختيار التخصص</b>
          <span className="ms-2 text-text-muted">
            {waiting.data ? `${count(waiting.data, N.student)} بانتظار التخصص` : "لا أحد بالانتظار"}
          </span>
        </span>
        <ChevronLeft size={16} className="shrink-0 text-text-muted" aria-hidden />
      </Link>
    </Card>
  );
}
