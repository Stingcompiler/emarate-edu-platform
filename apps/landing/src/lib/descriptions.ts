import type { Lang } from "./i18n";

/**
 * What search results show for the listing pages (review 2026-11 R44): without one they fell
 * back to «title — college name», 41–64 characters, too short to say what the page holds.
 * Each stays within 70–170 characters (scripts/seo-check.mjs). «{college}» is the name in the
 * site settings (owner, 2026-11-30: every word from the control panel), put in by Base.
 */
const DESCRIPTIONS = {
  about: [
    "عن {college}: رسالتها ورؤيتها وأقسامها الأكاديمية وقيادتها.",
    "About {college}: its mission, vision, academic departments and leadership.",
  ],
  contact: [
    "تواصل مع {college}: العنوان والهاتف والبريد، ونموذج استفسار يصل إلى الجهة المختصة.",
    "Contact {college}: address, phone, email and an enquiry form that reaches the right office.",
  ],
  programs: [
    "برامج {college}: الدرجة والمدة والساعات والرسوم وحالة التقديم لكل برنامج، مع البحث والتصفية.",
    "Programmes at {college}: degree, duration, credit hours, fees and admission status for each.",
  ],
  departments: [
    "الأقسام الأكاديمية في {college}: نبذة كل قسم وبرامجه وأعضاء هيئة التدريس فيه.",
    "Academic departments of {college}: each department's overview, programmes and teaching staff.",
  ],
  announcements: [
    "إعلانات {college} الرسمية للطلاب والمتقدمين والزوار، مرتبة من الأحدث إلى الأقدم.",
    "Official announcements from {college} for students, applicants and visitors, newest first.",
  ],
  calendar: [
    "التقويم الأكاديمي ل{college}: مواعيد الفصول الدراسية والتسجيل والامتحانات والإجازات.",
    "The academic calendar of {college}: term dates, registration, examinations and holidays.",
  ],
  news: [
    "أخبار {college}: ما يجري في الأقسام من أنشطة وإنجازات، مرتبة من الأحدث إلى الأقدم.",
    "News from {college}: what happens in its departments, activities and achievements, newest first.",
  ],
  regulations: [
    "اللوائح والأنظمة المنشورة في {college}: الدراسة والامتحانات والسلوك الطلابي.",
    "Published regulations of {college}: study, examinations and student conduct.",
  ],
  events: [
    "فعاليات {college} القادمة والسابقة، مع مواعيدها وأماكنها وتفاصيل كل فعالية.",
    "Upcoming and past events at {college}, with the date, venue and details of each.",
  ],
} as const;

export function pageDescription(lang: Lang, page: keyof typeof DESCRIPTIONS): string {
  return DESCRIPTIONS[page][lang === "ar" ? 0 : 1];
}
