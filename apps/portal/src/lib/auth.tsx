import { LOGO_ICON } from "./site";
import type { Schemas } from "@ecst/api";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router";

import { api } from "./api";

export type Me = Schemas["Me"];

/** The signed-in user (null when signed out). All permission checks in the UI
 *  read `capabilities` from here; the server enforces them again. */
export function useMe() {
  return useQuery({
    queryKey: ["me"],
    queryFn: async (): Promise<Me | null> => {
      const { data, response } = await api.GET("/api/v1/me");
      if (response.status === 401) return null;
      if (!data) throw new Error(`HTTP ${response.status}`);
      return data;
    },
    staleTime: 5 * 60_000,
    // RequireAuth explains a failed check itself (the «تعذّر الاتصال» screen).
    meta: { silent: true },
  });
}

export function hasRole(me: Me | null | undefined, ...roles: string[]): boolean {
  return !!me?.roles.some((r) => roles.includes(r.role));
}

/** Reads the department's pages narrowed to a programme: its head or supervisor, holding no
 *  department role and no college-wide one, which reads whole departments there. */
export function programmeOnly(me: Me | null | undefined, capability = "courses.view"): boolean {
  return (
    hasRole(me, "program_manager", "program_supervisor") &&
    !hasRole(me, "department_manager", "department_supervisor") &&
    !me?.capabilities?.[capability]?.everything
  );
}

/** The way back from a department page to its home, by what the reader runs. */
export function homeBack(me: Me | null | undefined) {
  return { label: programmeOnly(me) ? "لوحة البرنامج" : "لوحة القسم", to: "/department" };
}

/** A student who also works here (a TA, an HR employee…): their pages hold both. */
export function studiesAndWorks(me: Me | null | undefined): boolean {
  return !!me?.student && me.roles.some((r) => r.role !== "student");
}

export function useSignOut() {
  const client = useQueryClient();
  return async () => {
    await api.POST("/api/v1/auth/logout");
    // Everything goes, including ["me", …] (results, cases, courses): the next person on
    // this device must never see the previous one's data (review 2026-09-29, S1).
    client.clear();
    client.setQueryData(["me"], null);
  };
}

export function RequireAuth({
  children,
  allow,
  denied = null,
}: {
  children: ReactNode;
  /** The page's audience (lib/access.ts); signed-in users outside it see `denied`. */
  allow?: (me: Me) => boolean;
  denied?: ReactNode;
}) {
  const me = useMe();
  const location = useLocation();
  if (me.isPending) return <Splash />;
  // A failed check (rate limit, server down) is not a sign-out: keep the session and offer a retry.
  if (me.isError && me.data === undefined) return <Unavailable onRetry={() => void me.refetch()} />;
  if (!me.data) {
    const next = encodeURIComponent(location.pathname + location.search);
    return <Navigate to={`/login?next=${next}`} replace />;
  }
  // An administrator gave this account a temporary password: nothing else until it is changed.
  if (me.data.must_change_password) return <Navigate to="/change-password" replace />;
  if (allow && !allow(me.data)) return denied;
  return children;
}

function Unavailable({ onRetry }: { onRetry: () => void }) {
  return (
    <div className="grid min-h-dvh place-items-center bg-bg-subtle p-6 text-center" role="alert">
      <div className="space-y-3">
        <p className="font-semibold text-text">تعذّر الاتصال بالخادم مؤقتًا.</p>
        <p className="text-sm text-text-muted">جلستك ما زالت قائمة. أعد المحاولة بعد لحظات.</p>
        <button
          type="button"
          onClick={onRetry}
          className="min-h-11 rounded-md bg-primary px-5 text-sm font-semibold text-on-primary hover:bg-primary-hover"
        >
          إعادة المحاولة
        </button>
      </div>
    </div>
  );
}

export function Splash() {
  return (
    <div className="grid min-h-dvh place-items-center bg-bg-subtle" aria-busy="true">
      <img src={LOGO_ICON} alt="" width={64} height={64} className="size-16 rounded-full" />
    </div>
  );
}
