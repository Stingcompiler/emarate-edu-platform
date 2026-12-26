import {
  Award,
  BarChart3,
  Bell,
  BookOpen,
  Briefcase,
  Building2,
  CalendarDays,
  CalendarRange,
  ClipboardCheck,
  ClipboardList,
  Download,
  FileText,
  FileUp,
  TrendingUp,
  FolderLock,
  Gauge,
  Globe,
  GraduationCap,
  History,
  Inbox,
  KeyRound,
  LayoutDashboard,
  LayoutTemplate,
  Library,
  ListChecks,
  Megaphone,
  Radio,
  ScrollText,
  Search,
  Send,
  Settings,
  SlidersHorizontal,
  Sun,
  UserCheck,
  UserRound,
  Users,
  UserPlus,
  UsersRound,
  Trash2,
} from "lucide-react";

import type { NavItem } from "../components/AppShell";
import { hasRole, studiesAndWorks, type Me } from "./auth";

/** Roles that can compose notifications (docs/03 §8). HR writes HR notices instead. */
const SENDERS = [
  "system_admin",
  "system_supervisor",
  "head_registrar",
  "academic_affairs",
  "student_affairs",
  "department_manager",
  "department_supervisor",
  "program_manager",
  "program_supervisor",
  "teacher",
  "ta",
  "site_manager",
];

export function canCompose(me: Me | null | undefined): boolean {
  return hasRole(me, ...SENDERS);
}

export function can(me: Me | null | undefined, capability: string): boolean {
  return !!me?.capabilities?.[capability];
}

/** May send the capability's DELETE: the system supervisor holds what the admin holds but
 * deletes nothing, so a page hides its delete buttons by this (review 2026-11-10, R73). */
export function canDelete(me: Me | null | undefined, capability: string): boolean {
  return !!me?.deletes?.includes(capability);
}

/** The capability across the whole college, not only in some departments. */
export function canEverywhere(me: Me | null | undefined, capability: string): boolean {
  return !!me?.capabilities?.[capability]?.everything;
}

/**
 * Destinations that exist today, in priority order (the phone shows the first
 * four as tabs and the rest under «المزيد»). Role dashboards join as their
 * phases land; no link points to a page that isn't built.
 */
/** The teacher's day is their home; one who studies too has the student's day there, and this
 *  one at an address of its own. */
const teachingDay = (me: Me | null | undefined): NavItem =>
  me?.student
    ? { label: "يوم التدريس", to: "/teaching", icon: Sun }
    : { label: "اليوم", to: "/", icon: Sun };

/**
 * Department manager / supervisor: the dashboard keeps exactly its sections, in
 * this order (docs/02 §4.15, owner rule); new tabs are appended, never inserted.
 */
function departmentNav(me: Me | null | undefined, unread: number): NavItem[] {
  const teaches = hasRole(me, "teacher", "ta");
  // A programme's head and supervisor get the same pages, narrowed to the programme (owner,
  // 2026-11-13); those built by department only — the results files, the audit log, the
  // admissions report — are the department's roles' until they are built per programme.
  const department = hasRole(me, "department_manager", "department_supervisor");
  return [
    { label: "الرئيسية", to: "/department", icon: LayoutDashboard },
    { label: "المواد", to: "/department/courses", icon: BookOpen },
    { label: "المحاضرات", to: "/department/lectures", icon: Library },
    { label: "الأساتذة", to: "/department/teachers", icon: UserCheck },
    {
      label: department ? "طلاب القسم" : "طلاب البرنامج",
      to: "/department/students",
      icon: Users,
    },
    { label: "التقارير", to: "/reports", icon: BarChart3 },
    // The department's own sections never change (docs/02 D20); a programme role gets them
    // only where it holds the capability.
    ...(department || can(me, "results.manage")
      ? [{ label: "النتائج", to: "/result-imports", icon: FileUp, end: false }]
      : []),
    ...(department || can(me, "audit.view")
      ? [{ label: "سجل العمليات", to: "/department/audit", icon: History }]
      : []),
    ...(teaches ? [{ label: "موادي", to: "/courses", icon: BookOpen, end: false }] : []),
    // Additions (never replace the sections above).
    ...(teaches
      ? [
          { label: "أدائي", to: "/me/teaching", icon: Gauge },
          teachingDay(me),
          { label: "التصحيح", to: "/grading", icon: ClipboardCheck },
        ]
      : []),
    { label: "طلبات التسجيل", to: "/department/approvals", icon: ClipboardCheck },
    { label: "الاختبارات والامتحانات", to: "/exams", icon: ClipboardList, end: false },
    { label: "جلسات البث", to: "/live", icon: Radio, end: false },
    // The department's admissions (docs/03 §7; review 2026-10-25 decisions, item 7).
    ...(department || can(me, "reports.admissions")
      ? [{ label: "تقارير القبول", to: "/reports/admissions", icon: BarChart3 }]
      : []),
    // What the head reads of their own students and applicants (roles matrix).
    ...(can(me, "admissions.view")
      ? [{ label: "طلبات الالتحاق", to: "/applications", icon: FileText, end: false }]
      : []),
    ...(can(me, "results.view")
      ? [{ label: "السجل الأكاديمي", to: "/transcripts", icon: GraduationCap }]
      : []),
    ...(can(me, "cases.view")
      ? [{ label: "الحالات", to: "/cases", icon: FolderLock, end: false }]
      : []),
    { label: "اللوائح", to: "/regulations", icon: ScrollText, end: false },
    { label: "الإعلانات", to: "/announcements", icon: Megaphone, end: false },
    { label: "الإشعارات", to: "/notifications", icon: Bell, badge: unread },
    { label: "إشعار جديد", to: "/notifications/new", icon: Send },
    { label: "الإعدادات", to: "/settings", icon: Settings },
    { label: "تثبيت التطبيق", to: "/install", icon: Download },
  ];
}

/** A student's own pages: the phone keeps exactly five tabs, and what «أنا» leads to is listed on
 *  large screens only (desktop board: a secondary group). */
function studentNav(unread: number): { tabs: NavItem[]; more: NavItem[] } {
  const more = (label: string, to: string, icon: NavItem["icon"]): NavItem => ({
    label,
    to,
    icon,
    end: false,
    desktopOnly: true,
    group: "المزيد",
  });
  return {
    tabs: [
      { label: "اليوم", to: "/", icon: Sun },
      { label: "موادي", to: "/courses", icon: BookOpen, end: false },
      { label: "المهام", to: "/tasks", icon: ListChecks },
      { label: "الإشعارات", to: "/notifications", icon: Bell, badge: unread },
      { label: "أنا", to: "/me", icon: UserRound, end: false },
    ],
    more: [
      more("نتائجي", "/results", Award),
      more("الاختبارات والامتحانات", "/exams", ClipboardList),
      more("البث المباشر", "/live", Radio),
      more("الإعلانات", "/announcements", Megaphone),
      more("اللوائح", "/regulations", ScrollText),
      more("الإعدادات", "/settings", Settings),
    ],
  };
}

/** One menu out of several, each page once: the first list that has a page decides its place
 *  and its name. */
function joined(...lists: NavItem[][]): NavItem[] {
  const seen = new Set<string>();
  return lists.flat().filter((item) => !seen.has(item.to) && !!seen.add(item.to));
}

/** College-wide roles with a home and a nav of their own. */
const COLLEGE_ROLES = [
  "system_admin",
  "system_supervisor",
  "head_registrar",
  "registrar",
  "results_officer",
  "academic_affairs",
  "student_affairs",
  "hr",
  "site_manager",
];

/** Every role's pages (docs/03 §2: a person's rights are the sum of their roles). The role that
 *  leads keeps its menu as it is, and the others' pages come after it: the department's for
 *  whoever leads one (docs/02 D20), then the student's own, then the rest. */
export function navFor(me: Me | null | undefined, unread: number): NavItem[] {
  // A programme's head or supervisor works on the department's pages. One who is first a
  // college-wide role — academic affairs heading a programme — keeps that role's nav and gets
  // the programme as one more page (review 2026-11-13: it replaced their whole nav).
  const programme = hasRole(me, "program_manager", "program_supervisor");
  if (
    hasRole(me, "department_manager", "department_supervisor") ||
    (programme && !hasRole(me, ...COLLEGE_ROLES))
  ) {
    const mine = me?.student ? studentNav(unread) : { tabs: [], more: [] };
    const college = hasRole(me, ...COLLEGE_ROLES) ? staffNav(me, unread, false) : [];
    return joined(departmentNav(me, unread), college, mine.tabs, mine.more);
  }
  if (!me?.student) return staffNav(me, unread, true);
  const { tabs, more } = studentNav(unread);
  return joined(tabs, studiesAndWorks(me) ? staffNav(me, unread, false) : [], more);
}

/** Pages by role and capability. `leads`: this is the whole menu, so its first home is
 *  «الرئيسية»; after another role's pages each home goes by its own name. */
function staffNav(me: Me | null | undefined, unread: number, leads: boolean): NavItem[] {
  const programme = hasRole(me, "program_manager", "program_supervisor");
  const home = (name: string, to: string): NavItem => ({
    label: leads ? "الرئيسية" : name,
    to,
    icon: LayoutDashboard,
  });
  const items: NavItem[] = [];
  if (hasRole(me, "system_admin", "system_supervisor")) {
    items.push({ label: "إدارة النظام", short: "الرئيسية", to: "/system", icon: LayoutDashboard });
    items.push({ label: "المستخدمون", to: "/system/users", icon: Users, end: false });
    items.push({
      label: "الهيكل الأكاديمي",
      short: "الهيكل",
      to: "/system/structure",
      icon: Building2,
    });
    items.push({
      label: "إعدادات النظام",
      short: "الإعدادات",
      to: "/system/settings",
      icon: SlidersHorizontal,
    });
    items.push({
      label: "الأدوار والصلاحيات",
      short: "الأدوار",
      to: "/system/roles",
      icon: KeyRound,
      desktopOnly: true,
    });
    items.push({ label: "التدقيق", to: "/audit", icon: History });
    // Deletion requests to decide (owner, 2026-11-05).
    items.push({ label: "طلبات الحذف", to: "/system/deletions", icon: Trash2 });
  }
  if (hasRole(me, "results_officer")) items.push(home("مكتب النتائج", "/results-office"));
  if (hasRole(me, "academic_affairs")) items.push(home("الشؤون الأكاديمية", "/academic"));
  if (hasRole(me, "student_affairs")) items.push(home("شؤون الطلاب", "/affairs"));
  // HR starts on its own home (review 2026-09-29), not after the shared items.
  const hrHome =
    can(me, "hr.view") && !hasRole(me, "system_admin", "system_supervisor", "academic_affairs");
  if (hrHome) items.push(home("الموارد البشرية", "/hr"));
  // Admissions staff start on admissions: home, then applications, before notifications —
  // so «الطلبات» is a tab on the phone (review 2026-09-29).
  const admissions = can(me, "admissions.review");
  if (admissions) {
    items.push({ label: "القبول", short: "الرئيسية", to: "/registrar", icon: LayoutDashboard });
    items.push({ label: "الطلبات", to: "/applications", icon: FileText, end: false });
  }
  // Their programme's own page: the department's pages show such a role the whole college.
  const mine = me?.roles.find((r) => r.program != null)?.program;
  if (programme && mine != null)
    items.push({ label: "برنامجي", to: `/programs/${mine}`, icon: Library });
  if (hasRole(me, "teacher", "ta"))
    items.push({ label: "موادي", to: "/courses", icon: BookOpen, end: false });
  if (hasRole(me, "teacher", "ta")) {
    items.unshift(teachingDay(me));
    items.push({ label: "التصحيح", to: "/grading", icon: ClipboardCheck });
  }
  items.push({ label: "الإشعارات", to: "/notifications", icon: Bell, badge: unread });
  // After the four tabs a teacher uses most, so it sits in «المزيد» on a phone (decisions item 6).
  if (hasRole(me, "teacher", "ta")) items.push({ label: "أدائي", to: "/me/teaching", icon: Gauge });
  const teaches = hasRole(
    me,
    "teacher",
    "ta",
    "department_manager",
    "department_supervisor",
    "academic_affairs",
    "system_admin",
    "system_supervisor",
  );
  if (teaches)
    items.push({ label: "الاختبارات والامتحانات", to: "/exams", icon: ClipboardList, end: false });
  if (teaches) items.push({ label: "البث", to: "/live", icon: Radio, end: false });
  items.push({ label: "الإعلانات", to: "/announcements", icon: Megaphone, end: false });
  if (
    hasRole(me, "site_manager", "head_registrar", "registrar", "system_admin", "system_supervisor")
  ) {
    items.push({ label: "الاستفسارات", to: "/inquiries", icon: Inbox, end: false });
  }
  if (can(me, "content.manage"))
    items.push({ label: "محتوى الموقع", to: "/site", icon: Globe, end: false });
  if (can(me, "events.manage"))
    items.push({ label: "الفعاليات", to: "/events", icon: CalendarDays, end: false });
  // The site's «الكوادر», reviewed by academic affairs (owner, 2026-10-30).
  if (can(me, "staff_profiles.moderate"))
    items.push({ label: "الكوادر على الموقع", to: "/staff-profiles", icon: UsersRound });
  // Adding people to «الكوادر» and sorting them into groups (owner, 2026-11-09): a link of its
  // own, so it is not only a quick link inside «محتوى الموقع».
  if (can(me, "site_staff.manage"))
    items.push({ label: "تصنيف الكوادر", to: "/site-staff", icon: UserPlus });
  if (!admissions && can(me, "admissions.view"))
    items.push({ label: "الطلبات", to: "/applications", icon: FileText, end: false });
  if (can(me, "students.import")) {
    items.push({ label: "سجل الطلاب", to: "/students", icon: Users, end: false });
    items.push({ label: "استيراد الطلاب", to: "/student-imports", icon: FileUp, end: false });
  }
  if (can(me, "students.promote"))
    items.push({ label: "ترفيع الطلاب", to: "/student-promotion", icon: TrendingUp });
  if (
    can(me, "admissions.manage") &&
    hasRole(me, "head_registrar", "system_admin", "system_supervisor")
  )
    items.push({ label: "المسجلون", to: "/registrars", icon: UserCheck });
  if (can(me, "admissions.manage")) {
    items.push({ label: "دورات القبول", to: "/admissions/cycles", icon: CalendarRange });
    items.push({ label: "استمارات التقديم", to: "/admissions/forms", icon: LayoutTemplate });
  }
  if (can(me, "results.manage"))
    items.push({ label: "رفع النتائج", to: "/result-imports", icon: FileUp, end: false });
  if (can(me, "results.correct") || can(me, "results.approve")) {
    items.push({ label: "طلبات التعديل", to: "/result-corrections", icon: ClipboardCheck });
  }
  if (can(me, "results.correct"))
    items.push({ label: "بحث نتيجة", to: "/results/search", icon: Search });
  if (can(me, "results.settings")) {
    items.push({ label: "إعدادات العرض", to: "/results/settings", icon: SlidersHorizontal });
  }
  if (can(me, "reports.department"))
    items.push({ label: "التقارير", to: "/reports", icon: BarChart3 });
  if (can(me, "hr.view") && !hrHome)
    items.push({ label: "الموارد البشرية", to: "/hr", icon: Briefcase });
  if (can(me, "reports.teachers"))
    items.push({
      label: "مؤشرات الأساتذة",
      short: "المؤشرات",
      to: "/hr/teachers",
      icon: BarChart3,
      end: false,
    });
  if (can(me, "hr.view"))
    items.push({ label: "تقرير الأداء", short: "التقرير", to: "/hr/report", icon: FileText });
  if (can(me, "reports.admissions"))
    items.push({ label: "تقارير القبول", to: "/reports/admissions", icon: BarChart3 });
  if (can(me, "reports.affairs"))
    items.push({
      label: "تقارير شؤون الطلاب",
      short: "التقارير",
      to: "/reports/affairs",
      icon: BarChart3,
    });
  if (can(me, "results.view"))
    items.push({ label: "السجل الأكاديمي", to: "/transcripts", icon: GraduationCap });
  if (can(me, "cases.view"))
    items.push({ label: "الحالات", to: "/cases", icon: FolderLock, end: false });
  // Read by all the staff (docs/03 §7).
  items.push({ label: "اللوائح", to: "/regulations", icon: ScrollText, end: false });
  if (canCompose(me)) items.push({ label: "إشعار جديد", to: "/notifications/new", icon: Send });
  items.push({ label: "الإعدادات", to: "/settings", icon: Settings });
  items.push({ label: "تثبيت التطبيق", to: "/install", icon: Download });
  // The log of one's field of work (decisions item 8); last, so phone tabs stay as they were.
  if (can(me, "audit.domain") && !hasRole(me, "system_admin", "system_supervisor"))
    items.push({
      label: leads ? "سجل العمليات" : "سجل مجال العمل",
      to: "/audit",
      icon: History,
    });
  return hasRole(me, "system_admin", "system_supervisor") ? grouped(items) : items;
}

/** The system admin sees nearly every page: the sidebar groups them under headings
 *  (review 2026-09-29), in this order; the phone's first tabs stay the system ones. */
const GROUPS: [string, RegExp][] = [
  ["النظام", /^\/(system|audit)/],
  [
    "القبول والطلاب",
    /^\/(registrar|applications|admissions|students|student-imports|registrars|inquiries)/,
  ],
  [
    "الأكاديمي",
    /^\/(courses|exams|live|department|reports|hr|transcripts|cases|regulations|grading)/,
  ],
  ["النتائج", /^\/(result-imports|result-corrections|results)/],
  ["المحتوى والتواصل", /^\/(site|events|announcements|notifications\/new|staff-profiles)/],
];

function grouped(items: NavItem[]): NavItem[] {
  const rank = (item: NavItem) => {
    const i = GROUPS.findIndex(([, pattern]) => pattern.test(item.to));
    return i < 0 ? GROUPS.length : i;
  };
  return items
    .map((item, order) => ({ item, order, rank: rank(item) }))
    .sort((a, b) => a.rank - b.rank || a.order - b.order)
    .map(({ item, rank: r }) => ({ ...item, group: GROUPS[r]?.[0] ?? "عام" }));
}
