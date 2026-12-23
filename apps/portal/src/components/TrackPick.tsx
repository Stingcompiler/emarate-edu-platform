import type { Schemas } from "@ecst/api";

import { Chip } from "./ui";

type Program = Schemas["Program"];

/** Whether a course in this semester of the plan may be for some of the programme's tracks. */
export const branches = (program: Program | undefined, semester: number) =>
  !!program?.tracks?.length &&
  program.tracks_from_semester != null &&
  semester >= program.tracks_from_semester;

/** Who studies a course: every student of the programme, or one or more of its tracks
 * (owner, 2026-12-23). Nothing chosen means everyone. */
export function TrackPick({
  program,
  value,
  onChange,
}: {
  program: Program;
  value: number[];
  onChange: (tracks: number[]) => void;
}) {
  return (
    <div role="group" aria-label="لمن هذه المادة" className="col-span-full">
      <span className="mb-1 block text-xs text-text-muted">لمن هذه المادة</span>
      <span className="flex flex-wrap gap-2">
        <Chip active={!value.length} onClick={() => onChange([])}>
          كل الطلاب
        </Chip>
        {program.tracks.map((t) => (
          <Chip
            key={t.id}
            active={value.includes(t.id)}
            onClick={() =>
              onChange(value.includes(t.id) ? value.filter((id) => id !== t.id) : [...value, t.id])
            }
          >
            تخصص {t.name_ar}
          </Chip>
        ))}
      </span>
    </div>
  );
}
