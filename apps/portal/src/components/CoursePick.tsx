import { useQuery } from "@tanstack/react-query";

import { api, ok } from "../lib/api";
import { isCourseStaff } from "../lib/learning";
import { Select } from "./Select";
import { Notice } from "./ui";

/** The courses one may add to: taught, plus the department's for whoever runs it. */
export function useStaffedCourses() {
  const courses = useQuery({
    queryKey: ["me", "courses", "managed"],
    queryFn: async () =>
      ok(await api.GET("/api/v1/me/courses", { params: { query: { managed: true } } })) ?? [],
  });
  return { ...courses, data: courses.data?.filter(isCourseStaff) };
}

/**
 * «المادة» of something new. It starts empty unless the person came from a course's page: work
 * must never land in a course nobody chose (owner, 2026-12-25).
 */
export function CoursePick({
  value,
  onChange,
  disabled,
  className,
}: {
  value: number | undefined;
  onChange: (offering: number | undefined) => void;
  disabled?: boolean;
  className: string;
}) {
  const courses = useStaffedCourses();
  return (
    <>
      <Select
        aria-label="المادة"
        className={className}
        value={value ? String(value) : ""}
        disabled={disabled}
        onChange={(e) => onChange(Number(e.target.value) || undefined)}
      >
        <option value="">اختر المادة…</option>
        {(courses.data ?? []).map((c) => (
          <option key={c.offering_id} value={c.offering_id}>
            {c.code} — {c.name_ar}
          </option>
        ))}
      </Select>
      {courses.isError && <Notice>تعذّر تحميل موادك. حدّث الصفحة وحاول مجددًا.</Notice>}
      {courses.isSuccess && !courses.data?.length && (
        <Notice>لا مواد مسندة إليك في هذا الفصل.</Notice>
      )}
    </>
  );
}
