import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router";

import { api, everyPage } from "./api";
import { useMe } from "./auth";
import { ALL } from "../components/Pager";

type Scope = { everything?: boolean; departments?: number[]; programs?: number[] };

/**
 * The departments where this person holds ``capability``: a department role's own, and those
 * that hold a programme they head. The server lists every department to one who also has a
 * college-wide role, so the list alone does not say where this capability reaches.
 */
export function useScopeDepartments(capability: string) {
  const me = useMe();
  const scope = me.data?.capabilities?.[capability] as Scope | undefined;
  // Without the capability there is nothing to ask for, and the server may refuse the list.
  const holds = !!scope?.everything || !!scope?.departments?.length || !!scope?.programs?.length;
  const departments = useQuery({
    queryKey: ["departments"],
    enabled: holds,
    queryFn: async () =>
      everyPage((page) => api.GET("/api/v1/departments", { params: { query: { ...ALL, page } } })),
  });
  const byProgramme = !scope?.everything && !!scope?.programs?.length;
  const programs = useQuery({
    queryKey: ["programs"],
    enabled: byProgramme,
    queryFn: async () =>
      everyPage((page) => api.GET("/api/v1/programs", { params: { query: { ...ALL, page } } })),
  });
  const reached = new Set([
    ...(scope?.departments ?? []),
    ...(programs.data ?? [])
      .filter((p) => scope?.programs?.includes(p.id))
      .map((p) => p.department),
  ]);
  return {
    everything: !!scope?.everything,
    departments: (departments.data ?? []).filter((d) => scope?.everything || reached.has(d.id)),
    loading:
      me.isPending || (holds && departments.isPending) || (byProgramme && programs.isPending),
  };
}

/**
 * The department the dashboard is about: a department role's own department
 * (the first, if several); college-wide roles see the first department and switch with
 * `?department=` — read from the router, so the switcher (DepartmentSwitch) and links
 * update the page (review 2026-09-29, P6). A programme's head or supervisor (owner,
 * 2026-11-13) works in the department that holds their programme: the server lists that
 * department to them and narrows every list on these pages to the programme.
 */
export function useDepartment() {
  const [params] = useSearchParams();
  const { departments: choices, loading } = useScopeDepartments("courses.view");
  const fromUrl = Number(params.get("department")) || undefined;
  const department = choices.find((d) => d.id === fromUrl) ?? choices[0];
  return { id: department?.id, department, choices, loading };
}

export function useCurrentTerm() {
  return useQuery({
    queryKey: ["terms", "current"],
    queryFn: async () => {
      const list = await everyPage((page) =>
        api.GET("/api/v1/terms", { params: { query: { ...ALL, page, is_current: true } } }),
      );
      return list[0] ?? null;
    },
  });
}

export function useOfferings(department?: number, term?: number) {
  return useQuery({
    queryKey: ["offerings", department, term],
    enabled: !!department && !!term,
    queryFn: async () =>
      everyPage((page) =>
        api.GET("/api/v1/offerings", {
          params: { query: { course__department: department, term, page_size: 100, page } },
        }),
      ),
  });
}
