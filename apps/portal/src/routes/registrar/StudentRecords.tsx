import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";

import { DeleteEverythingDialog } from "../../components/DeleteEverything";
import { PortalShell } from "../../components/PortalShell";
import { StudentForm } from "../../components/StudentForm";
import { TracksLink } from "../../components/TracksLink";
import { Avatar, Button, Card, Chip, FilterBar, StatusBadge } from "../../components/ui";
import { api, ok } from "../../lib/api";
import { useMe } from "../../lib/auth";
import { can, canEverywhere } from "../../lib/nav";
import { levelSemester, programTrack } from "../../lib/format";
import { Picker, initials, counted, num, useDepartments } from "../../lib/reports";
import { Pager, useLastPage } from "../../components/Pager";
import { useKept, useKeptNumber, useKeptPage, useKeptText } from "../../lib/kept";
import { WhenEmpty } from "../../components/WhenEmpty";

export const STUDENT_STATUS: Record<string, string> = {
  active: "منتظم",
  suspended: "موقوف",
  graduated: "متخرج",
  withdrawn: "منسحب",
};

/** «سجل الطلاب» for the head registrar (college-wide): search, filters, open a record; the
 * holders of ``students.manage`` add a student by hand beside the import (owner, 2026-11-08). */
export function StudentRecords() {
  const me = useMe();
  const canAdd = canEverywhere(me.data, "students.manage");
  const departments = useDepartments();
  const [department, setDepartment] = useKeptNumber("department");
  const [search, setSearch] = useKeptText();
  const [level, setLevel] = useKeptNumber("level");
  // Who has made their account and who has not yet (owner, 2026-12-16), to follow them up.
  const [made, setMade] = useKept("account", "", ["", "yes", "no"]);
  const account = made === "" ? undefined : made === "yes";
  const setAccount = (value: boolean | undefined) =>
    setMade(value === undefined ? "" : value ? "yes" : "no");
  const [page, setPage] = useKeptPage();
  const filters = { department, search: search || undefined, level, has_account: account };
  const list = useQuery({
    queryKey: ["students", "records", department, search, level, account, page],
    queryFn: async () =>
      ok(await api.GET("/api/v1/students", { params: { query: { ...filters, page } } })) ?? null,
  });
  useLastPage(list.error, page, setPage);
  // How many of the students the other filters show have an account, and how many not: the
  // chips carry their counts, so the follow-up's size is known before choosing.
  const accounts = useQuery({
    queryKey: ["students", "records", "accounts", department, search, level],
    queryFn: async () => {
      const count = async (has_account: boolean) =>
        ok(
          await api.GET("/api/v1/students", {
            params: { query: { ...filters, has_account, page_size: 1 } },
          }),
        )?.count ?? 0;
      const [made, missing] = await Promise.all([count(true), count(false)]);
      return { made, missing };
    },
  });
  const rows = list.data?.results ?? [];
  // The system admin deletes many students at once, with everything they hold (owner,
  // 2026-11-15): picked one by one on any page, or every student the filters show.
  const deletes = can(me.data, "records.delete_all");
  const client = useQueryClient();
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [deleting, setDeleting] = useState(false);
  const [gathering, setGathering] = useState(false);
  const toggle = (id: string) =>
    setPicked((now) => {
      const next = new Set(now);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  const pickAllShown = async () => {
    setGathering(true);
    const ids = new Set(picked);
    for (let n = 1; ; n++) {
      const found = ok(
        await api.GET("/api/v1/students", {
          params: { query: { ...filters, page: n, page_size: 100 } },
        }),
      );
      for (const r of found?.results ?? []) ids.add(r.public_id);
      if (!found?.next) break;
    }
    setPicked(ids);
    setGathering(false);
  };
  const box = (id: string, name: string) =>
    deletes && (
      <input
        type="checkbox"
        aria-label={`تحديد ${name}`}
        checked={picked.has(id)}
        onChange={() => toggle(id)}
        className="size-5 shrink-0 accent-danger"
      />
    );
  return (
    <PortalShell
      title={counted("سجل الطلاب", list.data?.count)}
      titleAction={
        <span className="flex items-center gap-3">
          {can(me.data, "students.import") && (
            <Link to="/student-imports" className="text-sm font-semibold text-primary">
              استيراد
            </Link>
          )}
          {canAdd && (
            <Link
              to="/students/new"
              className="tap-44 inline-flex min-h-10 items-center gap-1 rounded-full bg-primary px-3 text-sm font-semibold text-on-primary"
            >
              <Plus size={16} aria-hidden />
              طالب
            </Link>
          )}
        </span>
      }
    >
      <FilterBar>
        <div className="flex flex-wrap items-center gap-2">
          <input
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="بحث بالاسم أو رقم النظام"
            aria-label="بحث بالاسم أو رقم النظام"
            className="min-h-10 flex-1 rounded-full border border-border-soft bg-surface px-4 text-sm sm:max-w-sm"
          />
          <Picker
            label="القسم"
            value={department}
            items={departments.data ?? []}
            name={(d) => d.name_ar}
            onChange={(v) => {
              setDepartment(v);
              setPage(1);
            }}
            all="الكل"
          />
        </div>
        <div className="mt-2 flex flex-wrap gap-2">
          {[undefined, 1, 2, 3, 4, 5].map((l) => (
            <Chip
              key={l ?? 0}
              active={level === l}
              onClick={() => {
                setLevel(l);
                setPage(1);
              }}
            >
              {l ? `المستوى ${num(l)}` : "كل المستويات"}
            </Chip>
          ))}
        </div>
        <div className="mt-2 flex flex-wrap items-center gap-2" role="group" aria-label="الحساب">
          {(
            [
              [undefined, "كل الحسابات", undefined],
              [true, "مفعّل", accounts.data?.made],
              [false, "لم يفعّل", accounts.data?.missing],
            ] as const
          ).map(([value, label, n]) => (
            <Chip
              key={label}
              active={account === value}
              onClick={() => {
                setAccount(value);
                setPage(1);
              }}
            >
              {label}
              {n !== undefined && <span className="text-xs opacity-75">{num(n)}</span>}
            </Chip>
          ))}
        </div>
      </FilterBar>
      <TracksLink />
      {deletes && (
        <div className="mt-3 flex flex-wrap items-center gap-2" data-bulk-delete>
          <Button
            size="sm"
            variant="secondary"
            disabled={gathering || !(list.data?.count ?? 0)}
            why={gathering ? "جارٍ التحديد" : "لا طلاب في نتائج التصفية"}
            onClick={() => void pickAllShown()}
          >
            {gathering ? "جارٍ التحديد…" : `تحديد كل نتائج التصفية (${num(list.data?.count)})`}
          </Button>
          {picked.size > 0 && (
            <>
              <Button size="sm" variant="danger" onClick={() => setDeleting(true)}>
                <Trash2 size={16} aria-hidden />
                حذف المحدَّدين ({num(picked.size)})
              </Button>
              <button
                type="button"
                className="tap-44 min-h-10 px-2 text-sm text-text-muted hover:text-text"
                onClick={() => setPicked(new Set())}
              >
                إلغاء التحديد
              </button>
            </>
          )}
        </div>
      )}
      {deleting && (
        <DeleteEverythingDialog
          kind="student"
          ids={[...picked]}
          onDone={() => {
            setPicked(new Set());
            void client.invalidateQueries({ queryKey: ["students"] });
          }}
          onClose={() => setDeleting(false)}
        />
      )}
      {/* Large screens: a table (review 2026-09-29 PR 7, «سجل الطلاب بجدول»); phones keep rows. */}
      <Card framed className="mt-4 hidden overflow-hidden lg:block">
        <table className="w-full text-sm">
          <thead className="bg-surface-alt text-xs text-text-muted">
            <tr>
              {deletes && (
                <th scope="col" className="w-10 px-4 py-2">
                  <span className="sr-only">تحديد</span>
                </th>
              )}
              {["الطالب", "رقم النظام", "البرنامج", "المستوى والفصل", "الحساب", "الحالة"].map(
                (h) => (
                  <th key={h} scope="col" className="px-4 py-2 text-start font-medium">
                    {h}
                  </th>
                ),
              )}
            </tr>
          </thead>
          <tbody className="divide-y divide-border-soft">
            {rows.map((r) => (
              <tr key={r.public_id} className="hover:bg-surface-alt">
                {deletes && <td className="px-4 py-2.5">{box(r.public_id, r.full_name_ar)}</td>}
                <th scope="row" className="px-4 py-2.5 text-start font-normal">
                  <Link
                    to={`/students/${r.public_id}`}
                    className="flex items-center gap-3 font-semibold text-text hover:text-primary"
                  >
                    <Avatar text={initials(r.full_name_ar)} size="sm" tone="primary" />
                    {r.full_name_ar}
                  </Link>
                </th>
                <td className="px-4 py-2.5 text-text-muted">
                  <bdi className="num">{r.university_number}</bdi>
                </td>
                <td className="px-4 py-2.5 text-text-muted">
                  {programTrack(r.program_name, r.track_name)}
                </td>
                <td className="px-4 py-2.5">{levelSemester(r.level, r.semester)}</td>
                <td
                  className={`px-4 py-2.5 text-xs ${r.has_account ? "text-success-strong" : "text-text-muted"}`}
                >
                  {r.has_account ? "مفعّل" : "لم يفعّل"}
                </td>
                <td className="px-4 py-2.5">
                  <StatusBadge
                    status={
                      r.status === "active"
                        ? "approved"
                        : r.status === "suspended"
                          ? "rejected"
                          : "closed"
                    }
                    label={STUDENT_STATUS[r.status] ?? r.status}
                  />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {!rows.length && (
          <WhenEmpty of={list}>
            <p className="px-4 py-4 text-sm text-text-muted">لا نتائج.</p>
          </WhenEmpty>
        )}
      </Card>
      <Card className="mt-4 divide-y divide-border-soft lg:hidden">
        {rows.map((r) => (
          <div key={r.public_id} className="flex items-center gap-2 ps-[var(--d-pad)]">
            {box(r.public_id, r.full_name_ar)}
            <Link
              to={`/students/${r.public_id}`}
              className="flex min-w-0 flex-1 items-center gap-[var(--d-gap)] px-[var(--d-pad)] py-[var(--d-row)] hover:bg-surface-alt"
            >
              <Avatar text={initials(r.full_name_ar)} size="md" tone="primary" />
              <span className="min-w-0 flex-1">
                <b className="block truncate text-sm text-text">{r.full_name_ar}</b>
                <span className="text-xs text-text-muted">
                  <bdi className="num">{r.university_number}</bdi> ·{" "}
                  {programTrack(r.program_name, r.track_name)} ·{" "}
                  {levelSemester(r.level, r.semester)}
                  {r.has_account ? "" : " · لم يفعّل حسابه"}
                </span>
              </span>
              <StatusBadge
                status={
                  r.status === "active"
                    ? "approved"
                    : r.status === "suspended"
                      ? "rejected"
                      : "closed"
                }
                label={STUDENT_STATUS[r.status] ?? r.status}
              />
            </Link>
          </div>
        ))}
        {!rows.length && (
          <WhenEmpty of={list}>
            <p className="px-4 py-4 text-sm text-text-muted">لا نتائج.</p>
          </WhenEmpty>
        )}
      </Card>
      <Pager page={page} count={list.data?.count ?? 0} onPage={setPage} />
    </PortalShell>
  );
}

/** «طالب جديد» from the college-wide record (owner, 2026-11-08): any programme of any
 * department; the saved record opens next. */
export function NewStudent() {
  const navigate = useNavigate();
  const client = useQueryClient();
  return (
    <PortalShell title="طالب جديد" back={{ label: "سجل الطلاب", to: "/students" }}>
      <div className="max-w-xl">
        <StudentForm
          heading={false}
          onCancel={() => navigate("/students")}
          onSaved={(saved) => {
            client.invalidateQueries({ queryKey: ["students"] });
            navigate(`/students/${saved.public_id}`, { replace: true });
          }}
        />
      </div>
    </PortalShell>
  );
}
