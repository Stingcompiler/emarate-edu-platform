import { expect, test, vi } from "vitest";

import { ApiError, everyPage } from "./api";

const reply = (status: number) => new Response(null, { status });

test("everyPage reads the whole set, in order", async () => {
  const all = Array.from({ length: 650 }, (_, i) => i);
  const fetchPage = vi.fn(async (page: number) => ({
    data: { count: all.length, results: all.slice((page - 1) * 100, page * 100) },
    response: reply(200),
  }));
  expect(await everyPage(fetchPage)).toEqual(all);
  expect(fetchPage).toHaveBeenCalledTimes(7);
});

test("everyPage asks once for a short or empty list", async () => {
  for (const results of [[], [1, 2]]) {
    const fetchPage = vi.fn(async () => ({
      data: { count: results.length, results },
      response: reply(200),
    }));
    expect(await everyPage(fetchPage)).toEqual(results);
    expect(fetchPage).toHaveBeenCalledTimes(1);
  }
});

test("everyPage fails when any page fails, never a shorter list", async () => {
  const fetchPage = async (page: number) =>
    page === 1
      ? { data: { count: 2, results: [1] }, response: reply(200) }
      : { error: {}, response: reply(500) };
  await expect(everyPage(fetchPage)).rejects.toBeInstanceOf(ApiError);
});
