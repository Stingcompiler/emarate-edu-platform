import { describe, expect, it } from "vitest";

import { latinDigits } from "./digits";

describe("latinDigits", () => {
  it("reads Arabic-Indic and Eastern Arabic-Indic digits as 0–9", () => {
    expect(latinDigits("١٢٣٤٥٦")).toBe("123456");
    expect(latinDigits("۰۹۸۷۶۵")).toBe("098765");
    expect(latinDigits("٠١٢ 34-5٦")).toBe("012 34-56");
  });
  it("leaves everything else as it is", () => {
    expect(latinDigits("abc 123 ؟")).toBe("abc 123 ؟");
  });
});
