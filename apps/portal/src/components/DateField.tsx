import { useId, useRef, useState } from "react";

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
const BOX =
  "min-h-11 w-full min-w-0 rounded-md border border-border bg-surface px-2 text-sm font-normal text-text disabled:opacity-60 aria-invalid:border-danger lg:min-h-10";

type Kind = "date" | "datetime" | "time";
type DateParts = { day: string; month: string; year: string };
/** `half` is «ص» or «م»: the hour is written as the pages show it, 1–12. */
type TimeParts = { hour: string; minute: string; half: string };
type Parts = DateParts & TimeParts;

const DATE_KEYS = ["day", "month", "year"] as const;
const TIME_KEYS = ["hour", "minute", "half"] as const;
const keysOf = (kind: Kind) => [
  ...(kind === "time" ? [] : DATE_KEYS),
  ...(kind === "date" ? [] : TIME_KEYS),
];

/** `2026-09-15`, `2026-09-15T14:30` or `14:30` as the parts one types. */
export function partsOf(value: string, kind: Kind): Parts {
  const [date = "", time = ""] = kind === "time" ? ["", value] : value.split("T");
  const [year = "", month = "", day = ""] = date.split("-");
  const [h = "", minute = ""] = time.split(":");
  return {
    day: day && String(+day),
    month: month && String(+month),
    year,
    hour: h && String(+h % 12 || 12),
    minute,
    half: h && (+h < 12 ? "am" : "pm"),
  };
}

/** `2026-09-15`, or "" while a part is missing or the day is not in that month. */
export function isoOf({ day, month, year }: DateParts): string {
  if (!day || !month || !/^[12]\d{3}$/.test(year)) return "";
  const iso = `${year}-${month.padStart(2, "0")}-${day.padStart(2, "0")}`;
  const date = new Date(`${iso}T00:00:00Z`);
  return !Number.isNaN(date.getTime()) && date.toISOString().startsWith(iso) ? iso : "";
}

/** `14:30`, or "" while a part is missing or it is not an hour. */
export function clockOf({ hour, minute, half }: TimeParts): string {
  if (!hour || !minute || !half || +hour < 1 || +hour > 12 || +minute > 59) return "";
  const h = (+hour % 12) + (half === "pm" ? 12 : 0);
  return `${String(h).padStart(2, "0")}:${minute.padStart(2, "0")}`;
}

function valueOf(parts: Parts, kind: Kind): string {
  if (kind === "date") return isoOf(parts);
  if (kind === "time") return clockOf(parts);
  const [date, time] = [isoOf(parts), clockOf(parts)];
  return date && time && `${date}T${time}`;
}

/**
 * A date read as it is said in Arabic: the day, the month by its name, the year, from the right;
 * and the hour as the pages write it, with «ص» or «م». The browser's own fields order them by
 * the browser's language, not the page's, so the same date read month first or back to front
 * (owner, 2026-12-25). Every date and time of the portal is taken with this one.
 */
export function DateField({
  label,
  labelledBy,
  id,
  kind = "date",
  value,
  onChange,
  disabled,
  required,
  invalid,
  describedBy,
  row = false,
  labelClassName = "text-xs text-text-muted",
}: {
  /** Shown above the parts; or `labelledBy`, the id of a label the form draws itself. */
  label?: string;
  labelledBy?: string;
  /** The first part's id. */
  id?: string;
  kind?: Kind;
  /** `YYYY-MM-DD`, `YYYY-MM-DDTHH:MM` or `HH:MM` by `kind`; or "". */
  value: string;
  /** The value, or "" while it is not complete. `settled` is false when only some parts are
   *  filled: an optional date must not be saved as none then. */
  onChange: (value: string, settled: boolean) => void;
  disabled?: boolean;
  required?: boolean;
  invalid?: boolean;
  describedBy?: string;
  /** A row of a form card, like `Field`. */
  row?: boolean;
  labelClassName?: string;
}) {
  const own = useId();
  const group = useRef<HTMLDivElement>(null);
  const [parts, setParts] = useState(() => partsOf(value, kind));
  // The form was filled or cleared from outside: take its value over what is typed here.
  const [seen, setSeen] = useState(value);
  if (value !== seen) {
    setSeen(value);
    if (value !== valueOf(parts, kind)) setParts(partsOf(value, kind));
  }
  const [away, setAway] = useState(true);
  const set = (change: Partial<Parts>) => {
    const next = { ...parts, ...change };
    setParts(next);
    const whole = valueOf(next, kind);
    setSeen(whole);
    onChange(whole, !!whole || keysOf(kind).every((k) => !next[k]));
  };
  // A pick from a list is not typing: tell the form's «unsaved changes» about it.
  const pick = (change: Partial<Parts>) => {
    set(change);
    group.current?.dispatchEvent(new Event("input", { bubbles: true }));
  };
  const digits = (text: string, most: number) =>
    latinDigits(text).replace(/\D/g, "").slice(0, most);
  const setHour = (text: string) => {
    const hour = digits(text, 2);
    // Whoever writes 14 or 00 means the 24-hour clock.
    if (hour === "00") set({ hour: "12", half: "am" });
    else if (+hour > 12 && +hour < 24) set({ hour: String(+hour - 12), half: "pm" });
    else set({ hour });
  };
  const wrongDate =
    kind !== "time" && !!parts.day && !!parts.month && parts.year.length === 4 && !isoOf(parts);
  const wrongTime =
    kind !== "date" &&
    ((parts.hour.length === 2 && +parts.hour > 12) || (!!parts.minute && +parts.minute > 59));
  const filled = keysOf(kind).filter((k) => parts[k]).length;
  const partial = filled > 0 && filled < keysOf(kind).length;
  const common = { disabled, "aria-required": required || undefined };
  const badDate = wrongDate || invalid || undefined;
  const badTime = wrongTime || invalid || undefined;
  return (
    <div
      ref={group}
      role="group"
      aria-labelledby={labelledBy ?? own}
      aria-describedby={describedBy}
      onFocus={() => setAway(false)}
      onBlur={() => setAway(true)}
      className={row ? "border-b border-border-soft px-4 py-2.5 last:border-b-0" : "min-w-0"}
    >
      {label && (
        <span id={own} className={`mb-1 block ${labelClassName}`}>
          {label}
        </span>
      )}
      <div className="flex flex-wrap gap-2">
        {kind !== "time" && (
          <div className="grid min-w-0 flex-[1_1_14.5rem] grid-cols-[3rem_minmax(0,1fr)_4.25rem] gap-2">
            <input
              {...common}
              id={id}
              aria-label="اليوم"
              placeholder="اليوم"
              inputMode="numeric"
              autoComplete="off"
              value={parts.day}
              onChange={(e) => set({ day: digits(e.target.value, 2) })}
              aria-invalid={badDate}
              className={`${BOX} text-center`}
            />
            <Select
              {...common}
              aria-label="الشهر"
              value={parts.month}
              onChange={(e) => pick({ month: e.target.value })}
              aria-invalid={badDate}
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
              {...common}
              aria-label="السنة"
              placeholder="السنة"
              inputMode="numeric"
              autoComplete="off"
              value={parts.year}
              onChange={(e) => set({ year: digits(e.target.value, 4) })}
              aria-invalid={badDate}
              className={`${BOX} text-center`}
            />
          </div>
        )}
        {kind !== "date" && (
          <div className="flex min-w-0 gap-2">
            {/* 10:30 is written from the left in Arabic too. */}
            <div dir="ltr" className="flex items-center gap-1">
              <input
                {...common}
                id={kind === "time" ? id : undefined}
                aria-label="الساعة"
                placeholder="--"
                inputMode="numeric"
                autoComplete="off"
                value={parts.hour}
                onChange={(e) => setHour(e.target.value)}
                aria-invalid={badTime}
                className={`${BOX} max-w-12 text-center`}
              />
              <span aria-hidden>:</span>
              <input
                {...common}
                aria-label="الدقيقة"
                placeholder="--"
                inputMode="numeric"
                autoComplete="off"
                value={parts.minute}
                onChange={(e) => set({ minute: digits(e.target.value, 2) })}
                aria-invalid={badTime}
                className={`${BOX} max-w-12 text-center`}
              />
            </div>
            <div className="w-24 shrink-0">
              <Select
                {...common}
                aria-label="صباحًا أو مساءً"
                value={parts.half}
                onChange={(e) => pick({ half: e.target.value })}
                aria-invalid={badTime}
                className={BOX}
              >
                <option value="">ص / م</option>
                <option value="am">صباحًا</option>
                <option value="pm">مساءً</option>
              </Select>
            </div>
          </div>
        )}
      </div>
      {wrongDate || wrongTime ? (
        <p role="alert" className="mt-1 text-xs font-normal text-danger-strong">
          {wrongDate
            ? "لا يوجد هذا اليوم في الشهر المختار."
            : "الساعة من 1 إلى 12، والدقيقة حتى 59."}
        </p>
      ) : (
        partial &&
        away && (
          <p className="mt-1 text-xs font-normal text-warning-strong">
            {kind === "date"
              ? "أكمل اليوم والشهر والسنة."
              : kind === "time"
                ? "أكمل الساعة والدقيقة، واختر صباحًا أو مساءً."
                : "أكمل التاريخ والساعة، واختر صباحًا أو مساءً."}
          </p>
        )
      )}
    </div>
  );
}
