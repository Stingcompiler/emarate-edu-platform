import { describe, expect, it } from "vitest";

import type { Me } from "./auth";
import { navFor } from "./nav";

const me = (roles: string[], extra: Partial<Me> = {}): Me =>
  ({
    public_id: "u",
    email: "u@ecst.test",
    full_name_ar: "مستخدم",
    roles: roles.map((role, id) => ({ id, role })),
    capabilities: {},
    creatable_roles: [],
    grantable_roles: [],
    student: null,
    ...extra,
  }) as unknown as Me;

// What the phone shows (desktop-only items live in the sidebar alone).
const labels = (m: Me) =>
  navFor(m, 0)
    .filter((i) => !i.desktopOnly)
    .map((i) => i.label);

describe("navFor", () => {
  it("keeps the department manager's sections in their original order (docs/02 D20)", () => {
    const sections = labels(me(["department_manager"])).slice(0, 8);
    expect(sections).toEqual([
      "الرئيسية",
      "المواد",
      "المحاضرات",
      "الأساتذة",
      "طلاب القسم",
      "التقارير",
      "النتائج",
      "سجل العمليات",
    ]);
  });

  it("lists what a head may read: applications, records, cases and the regulations", () => {
    const head = me(["department_manager"], {
      capabilities: { "admissions.view": {}, "results.view": {}, "cases.view": {} },
    } as never);
    const all = labels(head);
    for (const page of ["طلبات الالتحاق", "السجل الأكاديمي", "الحالات", "اللوائح"])
      expect(all).toContain(page);
    expect(labels(me(["department_manager"]))).not.toContain("الحالات");
  });

  it("gives every role of the staff the regulations, once", () => {
    for (const role of ["teacher", "ta", "hr", "registrar", "site_manager", "results_officer"])
      expect(labels(me([role])).filter((l) => l === "اللوائح")).toHaveLength(1);
  });

  it("gives a programme's head the department's pages, about the programme", () => {
    const head = labels(
      me(["program_manager"], { capabilities: { "results.manage": {} } } as never),
    );
    expect(head.slice(0, 7)).toEqual([
      "الرئيسية",
      "المواد",
      "المحاضرات",
      "الأساتذة",
      "طلاب البرنامج",
      "التقارير",
      "النتائج",
    ]);
    // Pages the server gives them no capability for stay out.
    expect(labels(me(["program_supervisor"]))).not.toContain("سجل العمليات");
  });

  it("keeps a college-wide role's nav when it also heads a programme", () => {
    const holder = me(["academic_affairs", "program_manager"]);
    holder.roles[1]!.program = 7;
    const both = navFor(holder, 0);
    expect(both.map((i) => i.to)).toContain("/academic");
    expect(both.find((i) => i.to === "/programs/7")?.label).toBe("برنامجي");
    expect(both.map((i) => i.label)).not.toContain("طلاب البرنامج");
  });

  it("gives the supervisor the same sections as the manager", () => {
    expect(labels(me(["department_supervisor"]))).toEqual(labels(me(["department_manager"])));
  });

  it("gives students exactly the five tabs", () => {
    const student = me(["student"], { student: { university_number: "26-IT-0001" } as never });
    expect(labels(student)).toEqual(["اليوم", "موادي", "المهام", "الإشعارات", "أنا"]);
  });

  it("gives the system admin short one-word tab labels", () => {
    const tabs = navFor(me(["system_admin"]), 0).slice(0, 4);
    expect(tabs.map((i) => i.short ?? i.label)).toEqual([
      "الرئيسية",
      "المستخدمون",
      "الهيكل",
      "الإعدادات",
    ]);
  });

  it("starts the teacher on Today, courses and grading", () => {
    expect(labels(me(["teacher"])).slice(0, 3)).toEqual(["اليوم", "موادي", "التصحيح"]);
  });

  it("shows the unread count on notifications", () => {
    const item = navFor(me(["teacher"]), 4).find((i) => i.to === "/notifications");
    expect(item?.badge).toBe(4);
  });

  it("never links two items to the same page, even with every capability", () => {
    const everything = new Proxy({}, { get: () => ({ everything: true, departments: [] }) });
    for (const roles of [["system_admin"], ["department_manager", "teacher"], ["head_registrar"]]) {
      const paths = navFor(me(roles, { capabilities: everything as never }), 0).map((i) => i.to);
      expect(paths.filter((p, i) => paths.indexOf(p) !== i)).toEqual([]);
    }
  });
});

describe("admissions staff (review 2026-09-29)", () => {
  it("start on admissions, with applications before notifications", () => {
    const registrar = me(["registrar"], {
      capabilities: { "admissions.review": {}, "admissions.view": {} } as never,
    });
    const tabs = labels(registrar);
    expect(tabs.slice(0, 2)).toEqual(["القبول", "الطلبات"]);
    expect(tabs.indexOf("الطلبات")).toBeLessThan(tabs.indexOf("الإشعارات"));
    expect(tabs.filter((l) => l === "الطلبات")).toHaveLength(1);
  });
});

describe("one person, several roles (docs/03 §2)", () => {
  const student = { student: { university_number: "26-IT-0001" } as never };
  const paths = (m: Me) => navFor(m, 0).map((i) => i.to);
  const both = (roles: string[], capabilities: Record<string, unknown>, extra = {}) =>
    me(roles, { capabilities: capabilities as never, ...extra });

  it("keeps the student's five tabs first and adds a TA's work", () => {
    const m = both(["student", "ta"], {}, student);
    expect(labels(m).slice(0, 5)).toEqual(["اليوم", "موادي", "المهام", "الإشعارات", "أنا"]);
    for (const to of ["/teaching", "/grading", "/notifications/new", "/me/teaching", "/results"])
      expect(paths(m)).toContain(to);
    // On the phone too, not in the sidebar alone.
    expect(labels(m)).toContain("التصحيح");
  });

  it("gives an HR employee who studies the way to their work", () => {
    const m = both(["student", "hr"], { "hr.view": {}, "reports.teachers": {} }, student);
    expect(navFor(m, 0).find((i) => i.to === "/hr")?.label).toBe("الموارد البشرية");
    expect(paths(m)).toContain("/hr/teachers");
  });

  it("adds a college-wide role after the department's own sections", () => {
    const m = both(["department_manager", "student_affairs"], { "cases.view": {} });
    const alone = paths(both(["department_manager"], { "cases.view": {} }));
    expect(paths(m).slice(0, alone.length)).toEqual(alone);
    expect(navFor(m, 0).find((i) => i.to === "/affairs")?.label).toBe("شؤون الطلاب");
    expect(paths(m)).toContain("/cases");
  });

  it("gives a department manager who teaches or studies those pages too", () => {
    expect(paths(me(["department_manager", "teacher"]))).toEqual(
      expect.arrayContaining(["/", "/grading", "/courses"]),
    );
    const m = me(["department_manager", "teacher", "student"], student as never);
    expect(paths(m)).toEqual(expect.arrayContaining(["/", "/teaching", "/tasks", "/me"]));
  });

  it("names every page once, whatever the roles", () => {
    const everything = new Proxy({}, { get: () => ({ everything: true, departments: [] }) });
    for (const roles of [
      ["student", "ta"],
      ["student", "hr"],
      ["student", "system_admin"],
      ["student", "department_manager", "teacher"],
      ["department_manager", "student_affairs"],
      ["department_manager", "academic_affairs", "teacher"],
      ["program_manager", "student", "ta"],
    ]) {
      const extra = roles.includes("student") ? student : {};
      const items = navFor(both(roles, everything, extra), 0);
      for (const key of ["to", "label"] as const) {
        const values = items.map((i) => i[key]);
        expect(values.filter((v, i) => values.indexOf(v) !== i)).toEqual([]);
      }
    }
  });
});
