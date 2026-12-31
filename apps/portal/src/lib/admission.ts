type Cycle = { opens_at: string; closes_at: string; is_active?: boolean };
type Intake = { is_open?: boolean };

export type SiteState = { open: boolean; text: string };

/**
 * What the public site says of a cycle, and what to do when it says «closed». A programme read
 * «يقبل» in a cycle that was stopped and over, while the site offered nothing (owner,
 * 2026-12-31). The rule itself is the server's (`ProgramIntake.accepting`).
 */
export function onSite(cycle: Cycle, intakes: Intake[], now: number): SiteState {
  const shut = (text: string) => ({ open: false, text: `التقديم مغلق على الموقع: ${text}` });
  const over = Date.parse(cycle.closes_at) <= now;
  if (cycle.is_active === false)
    return shut(
      over
        ? "الدورة موقوفة وانتهى موعدها. من «تعديل» مدّد تاريخ الإغلاق وعلّم «الدورة جارية»، أو أنشئ دورة جديدة."
        : "الدورة موقوفة. من «تعديل» علّم «الدورة جارية».",
    );
  if (over) return shut("انتهى موعد الدورة. من «تعديل» مدّد تاريخ الإغلاق، أو أنشئ دورة جديدة.");
  if (Date.parse(cycle.opens_at) > now)
    return shut("لم يحن موعد فتح الدورة. يُفتح تلقائيًا في موعده.");
  if (!intakes.length) return shut("لا برامج في الدورة. أضفها من «إضافة برنامج».");
  if (!intakes.some((i) => i.is_open)) return shut("كل برامج الدورة مغلقة. افتح ما يقبل منها.");
  return {
    open: true,
    text: "التقديم مفتوح على الموقع للبرامج التي حالتها «يقبل». يظهر أي تغيير هناك خلال دقائق.",
  };
}
