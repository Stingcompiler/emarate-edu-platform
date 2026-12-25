import { useId, useState } from "react";

import { latinDigits } from "../lib/digits";
import { Select } from "./Select";

const MONTHS = [
  "يناير",
  "فبراير",
  "مارس",
  "أبريل",
  "مايو",
  "يونيو",
  "يوليو",
  "أغسطس",
  "سبتمبر",
  "أكتوبر",
  "نوفمبر",
  "ديسمبر",
];
const BOX = "min-h-10 w-full min-w-0 rounded-md border border-border bg-surface px-2 text-sm";

type Parts = { day: string; month: string; year: string };

const partsOf = (iso: string): Parts => {
  const [year = "", month = "", day = ""] = iso.split("-");
  return { day: day && String(+day), month: month && String(+month), year };
};

/** `2026-09-15`, or "" while a part is missing or the day is not in that month. */
export function isoOf({ day, month, year }: Parts): string {
  if (!day || !month || !/^[12]\d{3}$/.test(year)) return "";
  const iso = `${year}-${month.padStart(2, "0")}-${day.padStart(2, "0")}`;
  const date = new Date(`${iso}T00:00:00Z`);
  return !Number.isNaN(date.getTime()) && date.toISOString().startsWith(iso) ? iso : "";
}

/**
 * A date read as it is said in Arabic: the day, the month by its name, the year, from the right.
 * The browser's own date field orders them by the browser's language, not the page's, so the
 * same date read month first or back to front (owner, 2026-12-25).
 */
export function DateField({
  label,
  value,
  onChange,
}: {
  label: string;
  /** `YYYY-MM-DD` or "". */
  value: string;
  /** The date, or "" while it is not complete. */
  onChange: (iso: string) => void;
}) {
  const id = useId();
  const [parts, setParts] = useState(() => partsOf(value));
  // The form was filled or cleared from outside: take its date over what is typed here.
  const [seen, setSeen] = useState(value);
  if (value !== seen) {
    setSeen(value);
    if (value !== isoOf(parts)) setParts(partsOf(value));
  }
  const set = (change: Partial<Parts>) => {
    const next = { ...parts, ...change };
    setParts(next);
    const iso = isoOf(next);
    setSeen(iso);
    if (iso !== value) onChange(iso);
  };
  const digits = (text: string, most: number) =>
    latinDigits(text).replace(/\D/g, "").slice(0, most);
  const wrong = !!parts.day && !!parts.month && parts.year.length === 4 && !isoOf(parts);
  return (
    <div role="group" aria-labelledby={id} className="min-w-0">
      <span id={id} className="mb-1 block text-xs text-text-muted">
        {label}
      </span>
      <div className="grid grid-cols-[3rem_minmax(0,1fr)_4.25rem] gap-2">
        <input
          aria-label="اليوم"
          placeholder="اليوم"
          inputMode="numeric"
          autoComplete="off"
          value={parts.day}
          onChange={(e) => set({ day: digits(e.target.value, 2) })}
          aria-invalid={wrong || undefined}
          className={`${BOX} text-center`}
        />
        <Select
          aria-label="الشهر"
          value={parts.month}
          onChange={(e) => set({ month: e.target.value })}
          className={BOX}
        >
          <option value="">الشهر</option>
          {MONTHS.map((name, i) => (
            <option key={name} value={String(i + 1)}>
              {name}
            </option>
          ))}
        </Select>
        <input
          aria-label="السنة"
          placeholder="السنة"
          inputMode="numeric"
          autoComplete="off"
          value={parts.year}
          onChange={(e) => set({ year: digits(e.target.value, 4) })}
          aria-invalid={wrong || undefined}
          className={`${BOX} text-center`}
        />
      </div>
      {wrong && (
        <p role="alert" className="mt-1 text-xs text-danger-strong">
          لا يوجد هذا اليوم في الشهر المختار.
        </p>
      )}
    </div>
  );
}
