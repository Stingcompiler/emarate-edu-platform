/**
 * The college's clock (review 2026-12-24, P3). An exam opens at one moment, and everyone reads
 * it in the college's time: the emails always did, while the pages followed each device, so a
 * student in Dubai saw two hours for one exam. Whoever is elsewhere reads their own hour beside
 * it (``yourTime``) and why (``ZoneNote``). The server's TIME_ZONE is the same zone.
 */
export const ZONE = "Africa/Khartoum";
export const ZONE_LABEL = "بتوقيت الخرطوم";

const DAY = 86_400_000;
type Moment = string | number | Date;
const ms = (at: Moment) => new Date(at).getTime();

const parts = new Intl.DateTimeFormat("en-CA", {
  timeZone: ZONE,
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

/** A moment as the college's wall clock, the shape of a datetime-local field: 2026-10-05T23:59. */
export function toWall(at: Moment | null | undefined): string {
  if (at == null || at === "") return "";
  const p = Object.fromEntries(parts.formatToParts(ms(at)).map((x) => [x.type, x.value]));
  return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}`;
}

/** How far the college's clock is from UTC at a moment, in milliseconds. */
const offset = (at: number) => Date.parse(`${toWall(at)}Z`) - Math.floor(at / 60_000) * 60_000;

/** The moment (ISO) of a wall-clock time at the college, whatever the device's own zone. */
export function fromWall(wall: string): string {
  const asUtc = Date.parse(`${wall}Z`);
  const guess = asUtc - offset(asUtc);
  return new Date(asUtc - offset(guess)).toISOString();
}

/** The college's calendar day of a moment: 2026-10-05. */
export const dayOf = (at: Moment): string => toWall(at).slice(0, 10);

/** When the college's day of `at` begins, or the day `plus` days after it. */
export function dayStart(at: Moment, plus = 0): number {
  // Noon, so a day of 23 or 25 hours still lands on the right date.
  const noon = Date.parse(`${dayOf(at)}T12:00Z`) + plus * DAY;
  return Date.parse(fromWall(`${new Date(noon).toISOString().slice(0, 10)}T00:00`));
}

/** Whether this device's clock reads another hour than the college's. */
export const elsewhere = (at: Moment = Date.now()): boolean =>
  offset(ms(at)) !== -new Date(at).getTimezoneOffset() * 60_000;

/** «12:00 ص بتوقيتك», with the weekday when it is another day there; empty at the college. */
export function yourTime(at: Moment): string {
  if (!elsewhere(at)) return "";
  const d = new Date(at);
  const here = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const text = d.toLocaleTimeString("ar-u-nu-latn", {
    ...(here === dayOf(at) ? {} : { weekday: "long" }),
    hour: "numeric",
    minute: "2-digit",
  });
  return `${text} بتوقيتك`;
}
