import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

import { afterEach, describe, expect, it } from "vitest";

import { fmtDate, when } from "./format";
import { dueLabel } from "./learning";
import { dayOf, dayStart, elsewhere, fromWall, toWall, yourTime } from "./time";

// Node reads the zone again when TZ changes: the same page on a phone in another country.
const home = process.env.TZ;
const on = (zone: string) => {
  process.env.TZ = zone;
};
afterEach(() => on(home!));

const OPENS = "2026-10-05T21:30:00Z"; // 23:30 in Khartoum, 01:30 the next day in Dubai

describe("the college's clock on any device (review 2026-12-24, P3)", () => {
  it.each(["Africa/Khartoum", "Asia/Dubai", "America/New_York", "Asia/Kolkata"])(
    "%s reads and writes the same moment",
    (zone) => {
      on(zone);
      expect(toWall(OPENS)).toBe("2026-10-05T23:30");
      expect(fromWall("2026-10-05T23:30")).toBe("2026-10-05T21:30:00.000Z");
      expect(dayOf(OPENS)).toBe("2026-10-05");
      expect(new Date(dayStart(OPENS)).toISOString()).toBe("2026-10-04T22:00:00.000Z");
      expect(new Date(dayStart(OPENS, 1)).toISOString()).toBe("2026-10-05T22:00:00.000Z");
      expect(fmtDate("2026-10-05")).toBe("5 أكتوبر 2026");
      expect(fmtDate(OPENS)).toBe("5 أكتوبر 2026");
      const day = new Date("2026-10-04T10:00:00Z");
      expect(when(OPENS, day)).toMatch(/^غدًا 11:30/);
      expect(dueLabel(OPENS, day.getTime())).toMatch(/^غدًا 11:30/);
    },
  );

  it("adds the reader's own hour only where it differs, with the day when that differs too", () => {
    expect(elsewhere(OPENS)).toBe(false);
    expect(yourTime(OPENS)).toBe("");
    on("Asia/Dubai");
    expect(elsewhere(OPENS)).toBe(true);
    expect(yourTime(OPENS)).toMatch(/^الثلاثاء.*1:30.*بتوقيتك$/);
    expect(yourTime("2026-10-05T08:00:00Z")).toMatch(/^12:00\s?م بتوقيتك$/);
  });

  it("no page formats a moment in the device's zone by accident", () => {
    const here = join(import.meta.dirname, "..");
    // «Saved at»: a moment on this device. And the two files that compare the two clocks.
    const device = /lib\/time\.ts$|ZoneNote\.tsx$|exams\/TakeExam\.tsx$|visitor\/Apply\.tsx$/;
    const files = (readdirSync(here, { recursive: true }) as string[]).filter(
      (f) => /\.tsx?$/.test(f) && !/\.test\./.test(f) && !device.test(f),
    );
    const wrong = files.filter((f) =>
      [
        ...readFileSync(join(here, f), "utf8").matchAll(
          /(DateTimeFormat|toLocale(?:Date|Time)String|new Date\([^()]*\)\s*\.toLocaleString)\([^)]{0,60}/g,
        ),
      ].some((m) => !m[0].includes("timeZone")),
    );
    expect(wrong).toEqual([]);
    const local = files.filter((f) =>
      /getTimezoneOffset|toDateString\(|setHours\(/.test(readFileSync(join(here, f), "utf8")),
    );
    expect(local).toEqual([]);
  });
});
