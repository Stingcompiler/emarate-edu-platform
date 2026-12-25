import { Clock } from "lucide-react";

import { elsewhere, ZONE, ZONE_LABEL } from "../lib/time";

const options = { hour: "numeric", minute: "2-digit" } as const;

/** One quiet line on the pages that show times, only for a device set to another hour. */
export function ZoneNote() {
  const now = new Date();
  if (!elsewhere(now)) return null;
  const at = (timeZone?: string) =>
    // The hour and its ص/م stay on one line.
    now.toLocaleTimeString("ar-u-nu-latn", { ...options, timeZone }).replace(/\s/g, "\u00a0");
  return (
    <p className="mb-4 flex items-start gap-2 text-xs leading-5 text-text-muted">
      <Clock size={14} className="mt-0.5 shrink-0" aria-hidden />
      <span>
        المواعيد {ZONE_LABEL} (الآن {at(ZONE)})، وجهازك {at()}.
      </span>
    </p>
  );
}
