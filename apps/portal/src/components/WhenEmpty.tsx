import type { ReactNode } from "react";
import { useSyncExternalStore } from "react";

import { queryErrors, retryFailed } from "../lib/queryClient";
import { ListStatus } from "./ui";

type Read = { isError: boolean; isLoading: boolean; isPending: boolean };

/**
 * «Nothing here», said only when the server said so (UX audit 2026-12-23: with the server down
 * a student read «لا مواد هذا الفصل»). Wrap a list's empty text in it with the reads the list
 * is made of: while they load it shows a placeholder, and when one failed it says so with a
 * way to try again.
 */
export function WhenEmpty({ of, children }: { of: Read | Read[]; children: ReactNode }) {
  const report = useSyncExternalStore(queryErrors.subscribe, queryErrors.get);
  const reads = Array.isArray(of) ? of : [of];
  // A read never asked because the one before it failed is not an empty answer either.
  const failed = reads.some((r) => r.isError || (r.isPending && !r.isLoading && report !== null));
  const loading = !failed && reads.some((r) => r.isLoading);
  if (!failed && !loading) return <>{children}</>;
  return (
    <ListStatus hasItems={false} loading={loading} failed={failed} onRetry={retryFailed} empty="" />
  );
}
