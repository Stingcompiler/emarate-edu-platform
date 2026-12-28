import { hasRole, type Me } from "./auth";
import { can, canCompose, canEverywhere } from "./nav";

/**
 * Who may open each portal page (review 2026-09-29, P2). The server enforces every read and
 * write; this only stops a page from rendering zeros, empty lists or forms that would be
 * refused — the user sees «غير مسموح» instead. Keep in step with navFor() in lib/nav.ts:
 * every link a role's navigation shows must be allowed here (the e2e sweep checks it).
 */
export type Allow = (me: Me) => boolean;

const anyone: Allow = () => true;
const student: Allow = (me) => !!me.student;
const role =
  (...roles: string[]): Allow =>
  (me) =>
    hasRole(me, ...roles);
const cap =
  (...capabilities: string[]): Allow =>
  (me) =>
    capabilities.some((c) => can(me, c));
const either =
  (...rules: Allow[]): Allow =>
  (me) =>
    rules.some((rule) => rule(me));

/** Adds coursework: a course's teacher or TA, or whoever runs its department. */
export const teaching = either(role("teacher", "ta"), cap("learning.manage"));
const learning = either(student, role("teacher", "ta"), cap("learning.view"));
/** Not a department's registrar: they write to applicants (docs/03 §7), no audience here. */
export const announcers = role(
  "system_admin",
  "system_supervisor",
  "head_registrar",
  "academic_affairs",
  "department_manager",
  "department_supervisor",
  "program_manager",
  "program_supervisor",
  "teacher",
  "ta",
  "site_manager",
);
const departmentPages = either(
  role(
    "department_manager",
    "department_supervisor",
    // A programme's head and supervisor: the same pages, narrowed to the programme.
    "program_manager",
    "program_supervisor",
    "academic_affairs",
    "system_admin",
    "system_supervisor",
  ),
);
const anyReport = cap(
  "reports.department",
  "reports.teachers",
  "reports.admissions",
  "reports.affairs",
);

export const ROUTE_ACCESS: Record<string, Allow> = {
  "/": anyone,
  "/courses": learning,
  "/courses/:id": learning,
  "/courses/:id/students": either(role("teacher", "ta"), cap("learning.view")),
  "/lectures/new": teaching,
  "/lectures/:id": learning,
  "/lectures/:id/edit": teaching,
  "/assignments/new": teaching,
  "/assignments/:id": learning,
  "/assignments/:id/edit": teaching,
  "/submissions/:id": either(role("teacher", "ta"), cap("learning.view")),
  "/grading": either(role("teacher", "ta"), cap("learning.manage")),
  // The teacher's day, for one whose home is the student's.
  "/teaching": role("teacher", "ta"),
  "/tasks": student,
  "/me": student,
  "/me/status": student,
  "/results-office": either(role("results_officer"), cap("settings.manage")),
  "/academic": either(role("academic_affairs"), cap("settings.manage")),
  "/affairs": either(role("student_affairs"), cap("settings.manage")),
  "/notifications": anyone,
  "/notifications/new": canCompose as Allow,
  "/settings": anyone,
  "/install": anyone,
  // TEMPORARY (plan 2026-11-12, phase 2): the site-link test page.
  "/link-test": role("system_admin"),
  "/results": student,
  "/results/search": cap("results.correct"),
  "/results/settings": cap("results.settings"),
  "/result-imports": cap("results.manage"),
  "/result-imports/:id": cap("results.manage"),
  "/result-corrections": cap("results.correct", "results.approve"),
  "/regulations": anyone,
  "/regulations/new": cap("regulations.manage"),
  "/regulations/:id": anyone,
  "/exams": learning,
  "/exams/new": teaching,
  "/exams/:id": learning,
  "/exams/:id/edit": teaching,
  "/exams/:id/monitor": either(role("teacher", "ta"), cap("learning.view")),
  "/exams/:id/stats": either(role("teacher", "ta"), cap("learning.view")),
  "/exam-attempts/:id": learning,
  "/exam-attempts/:id/submitted": learning,
  "/live": learning,
  "/live/new": teaching,
  "/live/:id/edit": teaching,
  "/announcements": anyone,
  "/announcements/new": announcers,
  "/inquiries": role(
    "site_manager",
    "head_registrar",
    "registrar",
    "system_admin",
    "system_supervisor",
  ),
  "/inquiries/:id": role(
    "site_manager",
    "head_registrar",
    "registrar",
    "system_admin",
    "system_supervisor",
  ),
  "/site": cap("content.manage"),
  "/site/pages/:id": cap("content.manage"),
  // The events manager writes news about its events (docs/03 §3.13).
  "/site/news/:id": cap("news.manage"),
  "/site/media": cap("content.manage"),
  "/site/redirects": cap("content.manage"),
  // «الكوادر» in groups (owner, 2026-11-09): the system and the site team.
  "/site-staff": cap("site_staff.manage"),
  "/events": cap("events.manage"),
  "/staff-profiles": cap("staff_profiles.moderate"),
  "/events/:id": cap("events.manage"),
  "/applications": cap("admissions.view"),
  "/applications/:id": cap("admissions.view"),
  "/applications/:id/print": cap("admissions.view"),
  "/admissions/cycles": cap("admissions.manage"),
  "/admissions/forms": cap("admissions.review", "admissions.manage"),
  "/registrar": cap("admissions.review"),
  "/students": cap("students.view"),
  // College-wide: the form lists every department's programmes (review 2026-11-08); a
  // department role adds from /department/students.
  "/students/new": (me) => canEverywhere(me, "students.manage"),
  // Deciding the tracks of a programme that branches (owner, 2026-12-23).
  "/students/tracks": cap("students.manage"),
  "/students/:id": cap("students.view"),
  "/student-imports": cap("students.import"),
  "/student-promotion": cap("students.promote"),
  "/student-imports/:id": cap("students.import"),
  "/registrars": role("head_registrar", "system_admin", "system_supervisor"),
  "/department": departmentPages,
  "/department/courses": departmentPages,
  "/department/lectures": departmentPages,
  "/department/teachers": departmentPages,
  // One department's own page (review 2026-11-12): whoever reads its members; the server
  // answers 404 for a department outside the reader's scope.
  "/departments/:id": cap("courses.view"),
  // One programme's page: its head and supervisor are appointed there (owner, 2026-11-13).
  "/programs/:id": cap("courses.view"),
  // Academic affairs reads the department's pages, not its lists of students (roles matrix).
  "/department/students": (me) => departmentPages(me) && can(me, "students.view"),
  // A head's requests to delete students or courses (owner, 2026-11-15).
  "/deletion-requests": either(cap("students.delete"), cap("courses.delete")),
  "/department/approvals": cap("registration.approve"),
  "/department/audit": cap("audit.view"),
  "/reports": cap("reports.department"),
  "/reports/admissions": cap("reports.admissions"),
  "/reports/affairs": cap("reports.affairs"),
  "/hr": cap("hr.view"),
  "/hr/teachers": cap("reports.teachers"),
  "/hr/teachers/:id": cap("reports.teachers"),
  "/me/teaching": role("teacher", "ta"),
  "/hr/notices/new": cap("hr.notify"),
  "/hr/report": either(cap("hr.view"), cap("reports.teachers")),
  "/hr-notices/:id": either(role("teacher", "ta"), cap("hr.notify")),
  "/transcripts": cap("results.view"),
  "/print/report/:id": anyReport,
  "/print/transcript/:number": either(student, cap("results.view")),
  "/print/my-results": student,
  "/cases": cap("cases.view"),
  "/cases/new": cap("cases.manage"),
  "/cases/:id": cap("cases.view"),
  "/system": cap("settings.manage"),
  "/system/users": cap("users.view"),
  "/system/users/:id": cap("users.view"),
  "/system/roles": cap("users.view"),
  "/system/structure": cap("structure.manage"),
  "/system/settings": cap("settings.manage"),
  "/system/deletions": cap("deletions.approve"),
  "/audit": cap("audit.view", "audit.domain"),
};

const RULES = Object.entries(ROUTE_ACCESS).map(
  ([path, allow]) => [new RegExp(`^${path.replace(/:[^/]+/g, "[^/]+")}$`), allow] as const,
);

/** May this person open the page at ``path`` (an address, with its ids and query)? A page links
 *  only where the answer is yes. An address of no page is left to the router. */
export function mayOpen(me: Me | null | undefined, path: string): boolean {
  if (!me) return false;
  const address = path.split(/[?#]/)[0]!;
  const rule = ROUTE_ACCESS[address] ?? RULES.find(([pattern]) => pattern.test(address))?.[1];
  return rule?.(me) ?? true;
}
