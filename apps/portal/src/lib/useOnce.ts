import { useRef } from "react";

/**
 * A write that must happen once (docs/05 §7): the server answers a repeat of the same key with
 * the first answer. A slow network that lost the reply is then safe to try again: the
 * notification is not sent twice. The key lives as long as what is sent stays the same, and
 * ``done`` ends it, so the same words can be sent again on purpose.
 */
export function useOnce() {
  const last = useRef<{ body: string; key: string } | null>(null);
  return {
    header(sent: unknown): { "Idempotency-Key": string } {
      const body = JSON.stringify(sent);
      if (last.current?.body !== body) last.current = { body, key: crypto.randomUUID() };
      return { "Idempotency-Key": last.current!.key };
    },
    done() {
      last.current = null;
    },
  };
}
