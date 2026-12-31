import { describe, expect, it } from "vitest";

import { onSite } from "./admission";

const now = Date.parse("2026-12-31T10:00:00Z");
const cycle = { opens_at: "2026-12-01T00:00:00Z", closes_at: "2027-01-31T00:00:00Z" };
const open = [{ is_open: false }, { is_open: true }];

describe("what the site says of a cycle", () => {
  it("is open with a running cycle and one open programme", () => {
    expect(onSite({ ...cycle, is_active: true }, open, now).open).toBe(true);
  });

  it.each([
    ["stopped", { ...cycle, is_active: false }, open, "الدورة موقوفة. "],
    [
      "stopped and over",
      { ...cycle, is_active: false, closes_at: "2026-11-30T00:00:00Z" },
      open,
      "موقوفة وانتهى موعدها",
    ],
    ["over", { ...cycle, closes_at: "2026-11-30T00:00:00Z" }, open, "انتهى موعد الدورة"],
    ["not open yet", { ...cycle, opens_at: "2027-01-05T00:00:00Z" }, open, "لم يحن"],
    ["without programmes", cycle, [], "لا برامج"],
    ["with every programme closed", cycle, [{ is_open: false }], "كل برامج الدورة مغلقة"],
  ])("says why it is closed: %s", (_, c, intakes, why) => {
    const state = onSite(c, intakes, now);
    expect(state.open).toBe(false);
    expect(state.text).toContain(why);
  });
});
