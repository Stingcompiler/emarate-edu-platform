import { createApiClient } from "@ecst/api";

/** One client for the whole portal. Same origin: the Vite proxy (dev) or the
 *  production reverse proxy forwards /api to Django. */
export const api = createApiClient();

/** A failed API call, with its HTTP status (404 = not found, 403 = not allowed…). */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly body: unknown,
  ) {
    super(`HTTP ${status}`);
  }
}

/**
 * The data of a successful call. A failed one throws, so a query reports `isError` (and the
 * error banner explains it) instead of looking like an empty list (review 2026-09-29, P1).
 */
export function ok<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.response.ok) return result.data as T;
  throw new ApiError(result.response.status, result.error);
}

type PageReply<T> = {
  data?: { count: number; results: T[] };
  error?: unknown;
  response: Response;
};

/** Pages asked for at the same moment: a long list must not use up the person's rate limit. */
const PAGES_AT_ONCE = 4;

/**
 * Every row of a list, page after page. The API gives at most 100 rows a page, so a screen that
 * groups, counts or searches the whole set must read them all: with the first page alone, what
 * comes after it looks as if it did not exist (audit 2026-12-21).
 */
export async function everyPage<T>(fetchPage: (page: number) => Promise<PageReply<T>>) {
  const first = ok(await fetchPage(1));
  const rows = [...(first?.results ?? [])];
  const pages = rows.length ? Math.ceil((first.count ?? 0) / rows.length) : 1;
  for (let page = 2; page <= pages; page += PAGES_AT_ONCE) {
    const size = Math.min(PAGES_AT_ONCE, pages - page + 1);
    const more = await Promise.all(Array.from({ length: size }, (_, i) => fetchPage(page + i)));
    for (const reply of more) rows.push(...(ok(reply)?.results ?? []));
  }
  return rows;
}

/** Like ok(), for something that may simply not exist yet (no submission so far): a 404 is
 *  `null`, not an error — so the page shows its empty state, not «لم نجد بعض ما تطلبه». */
export function okOrNone<T>(result: { data?: T; error?: unknown; response: Response }): T | null {
  return result.response.status === 404 ? null : ok(result);
}

/**
 * Open a link fetched after a click (a signed file URL, a meeting link). The tab opens during
 * the click — browsers, iOS in particular, block tabs opened after an `await` — and is sent to
 * the link once it arrives (review 2026-09-29, P13). No link: the tab closes.
 */
export async function openAfter(getUrl: () => Promise<string | null | undefined>) {
  const tab = window.open("about:blank", "_blank");
  try {
    const url = await getUrl();
    if (!url) tab?.close();
    else if (tab) {
      tab.opener = null;
      tab.location.href = url;
    } else window.location.href = url; // pop-ups blocked outright: open it here
  } catch (error) {
    tab?.close();
    throw error;
  }
}
