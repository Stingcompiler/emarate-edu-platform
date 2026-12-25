import { renderHook } from "@testing-library/react";
import { expect, it } from "vitest";

import { useOnce } from "./useOnce";

it("keeps one key for the same content, and changes it with the content or once it is done", () => {
  const { result } = renderHook(() => useOnce());
  const key = (sent: unknown) => result.current.header(sent)["Idempotency-Key"];
  const first = key({ title: "a" });
  expect(key({ title: "a" })).toBe(first);
  const second = key({ title: "b" });
  expect(second).not.toBe(first);
  result.current.done();
  expect(key({ title: "b" })).not.toBe(second);
});
