import type {
  Ref,
  ButtonHTMLAttributes,
  HTMLAttributes,
  InputHTMLAttributes,
  ComponentProps,
  ReactNode,
  TextareaHTMLAttributes,
} from "react";

import { ArrowRight, ChevronLeft, Eye, EyeOff, type LucideIcon } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";
import { Link } from "react-router";

import { SITE_URL, siteLink, useSiteLogo } from "../lib/site";
import { CountUp } from "./motion";
import { Select } from "./Select";

/** Small shared primitives for portal pages; tokens only (docs/06). */

export function Button({
  variant = "primary",
  size = "md",
  className = "",
  why,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "danger";
  /**
   * `sm` is compact on large screens only (36px, for toolbars and table rows); phones keep the
   * 44px touch target. Size the button with this, not with `min-h-*`/`px-*` in `className`:
   * the base classes below come later in the built CSS and win over smaller ones.
   */
  size?: "md" | "sm";
  ref?: Ref<HTMLButtonElement>;
  /**
   * What is missing, said under the button while it is disabled («أكمل البريد لإرسال الرمز»).
   * A button disabled by what the person has not filled in must say why (docs/ui-profile.md):
   * `pnpm lint:ui` flags a new one that does not.
   */
  why?: string;
}) {
  const styles = {
    primary: "bg-primary text-on-primary hover:bg-primary-hover disabled:opacity-60",
    danger: "bg-danger-strong text-on-primary hover:opacity-90 disabled:opacity-60",
    secondary: "border border-border bg-surface text-text hover:bg-surface-alt disabled:opacity-60",
    ghost: "text-primary hover:bg-primary-soft disabled:opacity-60",
  }[variant];
  const sizing = size === "sm" ? "min-h-11 px-4 lg:min-h-9 lg:px-3" : "min-h-11 px-4";
  const reason = why && props.disabled ? why : undefined;
  const id = useId();
  const button = (
    <button
      type="button"
      aria-describedby={reason ? id : undefined}
      {...props}
      className={`inline-flex items-center justify-center gap-2 rounded-md text-sm font-semibold transition-colors ${sizing} ${styles} ${className}`}
    />
  );
  if (!reason) return button;
  return (
    <>
      {button}
      <span id={id} className="mt-1.5 block text-center text-xs text-text-muted">
        {reason}
      </span>
    </>
  );
}

/**
 * A card is told apart by its surface and a soft shadow, not a line (docs/06 §5, `card-soft`).
 * `framed` is for a card that holds a table: tables keep their 1px frame.
 */
export function Card({
  children,
  className = "",
  framed = false,
  ...rest
}: HTMLAttributes<HTMLDivElement> & { framed?: boolean }) {
  const look = framed ? "rounded-lg border border-border-soft bg-surface" : "card-soft";
  return (
    <div {...rest} className={`${look} ${className}`}>
      {children}
    </div>
  );
}

export function SectionLabel({ children }: { children: ReactNode }) {
  return (
    // Section headings read as headings (boards: bold, dark), not as captions.
    <h2 className="mb-2 mt-6 px-1 text-sm font-bold text-text first:mt-0">{children}</h2>
  );
}

/** A labelled input row; several stack inside one Card as a grouped form (iOS style). */
export function Field({
  label,
  hint,
  error,
  requiredMark = false,
  ...props
}: InputHTMLAttributes<HTMLInputElement> & {
  label: string;
  hint?: string;
  error?: string;
  /** Marks the label with «*» (the input still carries `required` for the browser). */
  requiredMark?: boolean;
}) {
  return (
    <label className="block border-b border-border-soft px-4 py-2.5 last:border-b-0 focus-within:bg-primary-soft/30 focus-within:shadow-[inset_0_-2px_0_var(--focus-ring)]">
      <span className="block text-xs text-text-muted">
        {label}
        {requiredMark && (
          <span aria-hidden className="ms-0.5 text-danger-strong">
            *
          </span>
        )}
      </span>
      <input
        {...props}
        aria-invalid={error ? true : undefined}
        className="mt-0.5 block w-full bg-transparent text-base text-text outline-none placeholder:text-text-muted"
      />
      {hint && !error && <span className="mt-1 block text-xs text-text-muted">{hint}</span>}
      {error && <span className="mt-1 block text-xs text-danger-strong">{error}</span>}
    </label>
  );
}

/** A visible label above a bare input or select (add-rows laid out in a grid, not a grouped Card). */
export function Labeled({
  label,
  children,
  className = "",
}: {
  label: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <label className={`block min-w-0 ${className}`}>
      <span className="mb-1 block text-xs text-text-muted">{label}</span>
      {children}
    </label>
  );
}

/** A select with the same always-visible label as `Field`, to stack in one Card with fields. */
export function SelectField({
  label,
  hint,
  requiredMark = false,
  children,
  ...props
}: Omit<ComponentProps<typeof Select>, "className"> & {
  label: string;
  hint?: string;
  requiredMark?: boolean;
}) {
  return (
    <label className="block border-b border-border-soft px-4 py-2.5 last:border-b-0 focus-within:bg-primary-soft/30 focus-within:shadow-[inset_0_-2px_0_var(--focus-ring)]">
      <span className="block text-xs text-text-muted">
        {label}
        {requiredMark && (
          <span aria-hidden className="ms-0.5 text-danger-strong">
            *
          </span>
        )}
      </span>
      <Select
        {...props}
        className="mt-0.5 block min-h-9 w-full bg-transparent text-base text-text outline-none"
      >
        {children}
      </Select>
      {hint && <span className="mt-1 block text-xs text-text-muted">{hint}</span>}
    </label>
  );
}

export function TextArea({
  label,
  error,
  ...props
}: TextareaHTMLAttributes<HTMLTextAreaElement> & { label: string; error?: string }) {
  return (
    <label className="block border-b border-border-soft px-4 py-2.5 last:border-b-0 focus-within:bg-primary-soft/30 focus-within:shadow-[inset_0_-2px_0_var(--focus-ring)]">
      <span className="block text-xs text-text-muted">{label}</span>
      <textarea
        {...props}
        className="mt-0.5 block min-h-28 w-full resize-y bg-transparent text-base leading-relaxed text-text outline-none"
      />
      {error && <span className="mt-1 block text-xs text-danger-strong">{error}</span>}
    </label>
  );
}

export function Chip({
  active,
  children,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { active?: boolean }) {
  return (
    <button
      type="button"
      // A chip used as a tab states aria-selected itself; aria-pressed is for toggles only.
      aria-pressed={props.role ? undefined : active}
      {...props}
      className={`inline-flex min-h-11 shrink-0 items-center gap-1.5 rounded-full px-3.5 text-sm transition-colors lg:min-h-9 ${
        active
          ? "bg-text font-semibold text-bg"
          : "border border-border-soft bg-surface text-text hover:bg-surface-alt"
      }`}
    >
      {children}
    </button>
  );
}

/** A tab in a row of tabs: text only, the open one set in dark type on a faint ground. */
export function QuietTab({
  active,
  children,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { active?: boolean }) {
  return (
    <button
      type="button"
      aria-pressed={props.role ? undefined : active}
      {...props}
      className={`inline-flex min-h-11 shrink-0 items-center gap-1.5 rounded-md px-3 text-sm transition-colors lg:min-h-9 ${
        active
          ? "bg-surface-alt font-semibold text-text"
          : "text-text-muted hover:bg-surface-alt hover:text-text"
      }`}
    >
      {children}
    </button>
  );
}

export function Notice({
  tone = "danger",
  children,
}: {
  tone?: "danger" | "info" | "success" | "warning";
  children: ReactNode;
}) {
  const styles = {
    danger: "bg-danger-soft text-danger-strong",
    info: "bg-info-soft text-info-strong",
    success: "bg-success-soft text-success-strong",
    warning: "bg-warning-soft text-warning-strong",
  }[tone];
  return (
    <p
      role={tone === "danger" ? "alert" : "status"}
      className={`rounded-lg px-4 py-3 text-sm leading-relaxed ${styles}`}
    >
      {children}
    </p>
  );
}

export function EmptyState({
  icon,
  title,
  children,
}: {
  icon: ReactNode;
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center px-6 py-14 text-center">
      <div className="grid size-14 place-items-center rounded-full bg-surface-alt text-text-muted">
        {icon}
      </div>
      <p className="mt-4 font-semibold text-text">{title}</p>
      {children && (
        // A div: the text may come with a button (NoAccess), never valid inside a <p>.
        <div className="mt-1 max-w-sm text-sm leading-relaxed text-text-muted">{children}</div>
      )}
    </div>
  );
}

/**
 * Sign-in, registration, password reset, activation, the forced password change and «not
 * found» (owner, 2026-12-16: the sign-in page redesigned after his reference; then «remove the
 * navbar from the login page; just put the main link that leads to the main page»). No header:
 * one job (signing in) and one way back to the college's site, at the top. A blue band: on
 * large screens the portal's name (and, on sign-in and registration, the applicants' way in) on
 * one side, the form's card on the other over a lighter panel; the band ends on a ridge with a
 * line along it. Phones: the name on the band, the card rising out of it, the applicants' way
 * in under the card. The theme follows the saved choice; its switch is inside the portal.
 */
export function AuthLayout({
  title,
  subtitle,
  children,
  aside,
  applicants = false,
}: {
  title: string;
  subtitle?: string;
  children: ReactNode;
  /** Replaces the band's text on large screens (the registration page lists its steps). */
  aside?: ReactNode;
  /** Show applicants their way in (apply, track): sign-in and registration only. */
  applicants?: boolean;
}) {
  const logo = useSiteLogo();
  return (
    // Two font weights on the first screen a phone loads, as docs/09 asks (review 2026-11-10,
    // R92: the sign-in page fetched 400, 600 and 700 — 188 KB on 3G): here 600 draws as 700
    // and 500 as 400. The rest of the portal keeps its four.
    <div className="min-h-dvh bg-bg [&_.font-medium]:font-normal [&_.font-semibold]:font-bold">
      <div className="relative isolate flex flex-col overflow-hidden bg-primary-600 text-white lg:min-h-dvh">
        {/* The brand's accent along the top edge, where a header would begin. */}
        <div aria-hidden="true" className="absolute inset-x-0 top-0 h-1 bg-accent" />
        {/* The lighter panel the card stands on (large screens). */}
        <div
          aria-hidden="true"
          className="absolute inset-y-0 end-0 -z-10 hidden w-[36%] bg-primary-500 lg:block"
        />
        {/* The one way out: back to the college's site (the installed app opens the browser). */}
        <div className="mx-auto w-full max-w-6xl px-5 pt-3 sm:px-8 lg:pt-6">
          <a
            {...siteLink(SITE_URL)}
            className="-ms-1 inline-flex min-h-11 items-center gap-2 rounded-md px-1 text-sm font-semibold text-white/90 hover:text-white hover:underline focus-visible:text-white"
          >
            <ArrowRight size={18} aria-hidden className="ltr:rotate-180" />
            العودة إلى موقع الكلية
          </a>
        </div>
        <div className="mx-auto grid w-full max-w-6xl flex-1 items-center gap-6 px-5 pt-3 pb-16 sm:px-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,440px)] lg:gap-16 lg:px-8 lg:pt-4 lg:pb-36">
          <section className="lg:max-w-xl">
            <div className={aside ? "lg:hidden" : undefined}>
              <p className="text-2xl font-bold leading-snug sm:text-3xl lg:text-5xl lg:leading-tight">
                بوابة كلية الإمارات
              </p>
              <p className="mt-2 text-sm leading-7 opacity-90 lg:mt-5 lg:text-lg">
                تابع محاضراتك وواجباتك، واطّلع على مواعيد الاختبارات والامتحانات والنتائج.
              </p>
            </div>
            {aside ? (
              <div className="hidden lg:block">{aside}</div>
            ) : (
              applicants && (
                <div className="hidden lg:block">
                  <hr className="my-10 border-white/20" />
                  <ApplicantsWay onBand />
                </div>
              )
            )}
          </section>
          <main className="rounded-lg bg-surface px-5 py-8 text-text shadow-lg sm:px-10 sm:py-10">
            <div className="text-center">
              <img
                src={logo}
                alt=""
                width={72}
                height={72}
                className="mx-auto size-[4.5rem] rounded-full object-contain"
              />
              <h1 className="mt-4 text-2xl font-bold text-text sm:text-3xl">{title}</h1>
              {subtitle && <p className="mt-2 text-sm leading-6 text-text-muted">{subtitle}</p>}
            </div>
            <div className="mt-7">{children}</div>
          </main>
        </div>
        {/* The band ends on a ridge under the card, with a line along it. */}
        <svg
          aria-hidden="true"
          viewBox="0 0 1000 100"
          preserveAspectRatio="none"
          className="pointer-events-none absolute inset-x-0 bottom-0 h-12 w-full ltr:-scale-x-100 lg:h-24"
        >
          <path d="M0 62 L340 30 L1000 92 L1000 100 L0 100 Z" fill="var(--bg)" />
          <path
            d="M0 74 L340 42 L1000 100"
            fill="none"
            stroke="var(--color-primary-500)"
            strokeWidth="3"
            vectorEffect="non-scaling-stroke"
          />
        </svg>
      </div>
      {/* Phones: the applicants' way in under the card, and the college's name. */}
      <div className="mx-auto max-w-[440px] px-5 pt-4 pb-10 lg:hidden">
        {applicants && !aside && <ApplicantsWay />}
        <footer className="mt-8 text-center text-xs text-text-muted">
          كلية الإمارات للعلوم والتكنولوجيا
        </footer>
      </div>
    </div>
  );
}

/** Applicants need no account: apply, or follow an application, by email. */
function ApplicantsWay({ onBand = false }: { onBand?: boolean }) {
  const link = onBand
    ? "font-bold underline decoration-2 underline-offset-8 hover:opacity-80"
    : "font-bold text-primary underline decoration-2 underline-offset-8 hover:opacity-80";
  return (
    <div>
      <p className={`text-lg font-bold ${onBand ? "" : "text-text"}`}>
        هل ترغب في الالتحاق بالكلية؟
      </p>
      <p className={`mt-2 text-sm leading-6 ${onBand ? "opacity-90" : "text-text-muted"}`}>
        قدّم ببريدك الإلكتروني وتابع طلبك دون إنشاء حساب.
      </p>
      <p className="mt-4 flex gap-6 text-base">
        <Link to="/apply" className={`inline-flex min-h-11 items-center ${link}`}>
          قدّم الآن
        </Link>
        <Link to="/track" className={`inline-flex min-h-11 items-center ${link}`}>
          تابع طلبك
        </Link>
      </p>
    </div>
  );
}

/** A password field with a show/hide button (the board's field, plus a way to check typing). */
export function PasswordField({
  label,
  hint,
  ...props
}: Omit<InputHTMLAttributes<HTMLInputElement>, "type"> & { label: string; hint?: ReactNode }) {
  const [shown, setShown] = useState(false);
  // Hidden letters: an Arabic keyboard left on (after a name typed in the field above) is
  // only seen as «كلمة المرور غير صحيحة». Said, never refused: a password may be Arabic.
  const arabic = typeof props.value === "string" && /[\u0600-\u06FF]/.test(props.value);
  return (
    <label className="block border-b border-border-soft px-4 py-2.5 last:border-b-0 focus-within:bg-primary-soft/30 focus-within:shadow-[inset_0_-2px_0_var(--focus-ring)]">
      <span className="block text-xs text-text-muted">{label}</span>
      <span className="mt-0.5 flex items-center gap-2">
        <input
          {...props}
          type={shown ? "text" : "password"}
          className="block min-w-0 flex-1 bg-transparent text-base text-text outline-none placeholder:text-text-muted"
        />
        <button
          type="button"
          onClick={() => setShown((s) => !s)}
          aria-label={shown ? "إخفاء كلمة المرور" : "إظهار كلمة المرور"}
          aria-pressed={shown}
          className="-me-2 grid size-9 shrink-0 place-items-center rounded-md text-text-muted hover:bg-surface-alt hover:text-text"
        >
          {shown ? <EyeOff size={18} aria-hidden /> : <Eye size={18} aria-hidden />}
        </button>
      </span>
      {hint && <span className="mt-1 block text-xs text-text-muted">{hint}</span>}
      <span role="status" className="block text-xs font-semibold text-warning-strong">
        {arabic && !shown
          ? "لوحة المفاتيح عربية الآن. إن كانت كلمة مرورك بحروف إنجليزية فبدّل اللغة."
          : ""}
      </span>
    </label>
  );
}

/** First message of a problem+json error, preferring field errors. */
export function problemMessage(error: unknown, fallback = "حدث خطأ. أعد المحاولة."): string {
  if (error && typeof error === "object") {
    const body = error as { errors?: Record<string, string[]>; detail?: string };
    const first = body.errors && Object.values(body.errors)[0]?.[0];
    return first || body.detail || fallback;
  }
  return fallback;
}

const TONES = {
  neutral: "bg-neutral-soft text-neutral-strong",
  info: "bg-info-soft text-info-strong",
  warning: "bg-warning-soft text-warning-strong",
  success: "bg-success-soft text-success-strong",
  danger: "bg-danger-soft text-danger-strong",
} as const;

/** Status colours are fixed across the system (docs/06 §2.4). */
const STATUS_TONE: Record<string, keyof typeof TONES> = {
  draft: "neutral",
  closed: "neutral",
  superseded: "neutral",
  unpublished: "neutral",
  open: "info",
  new: "info",
  validated: "info",
  pending: "warning",
  has_errors: "warning",
  suggested: "warning",
  committed: "success",
  published: "success",
  approved: "success",
  decided: "success",
  converted: "success",
  pass: "success",
  rejected: "danger",
  dismissed: "danger",
  fail: "danger",
  absent: "danger",
  withdrawn: "neutral",
  incomplete: "warning",
};

export function StatusBadge({ status, label }: { status: string; label: string }) {
  const tone = TONES[STATUS_TONE[status] ?? "neutral"];
  return (
    <span
      className={`inline-flex shrink-0 items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${tone}`}
    >
      {/* A dot in the state's colour (mockups 2026-10-29); the word still says it. */}
      <span aria-hidden className="size-1.5 shrink-0 rounded-full bg-current" />
      {label}
    </span>
  );
}

/** Soft background + strong text pairs (AA in both themes) that tell courses apart. */
export const COURSE_TONES = {
  primary: "bg-primary-soft text-primary-700",
  success: "bg-success-soft text-success-strong",
  warning: "bg-warning-soft text-warning-strong",
  info: "bg-info-soft text-info-strong",
} as const;
export type CourseTone = keyof typeof COURSE_TONES;

/** A small rounded code tile (course code / initials), as on the boards. */
export function CodeTile({
  top,
  bottom,
  tone = "primary",
}: {
  top: string;
  bottom?: string;
  tone?: CourseTone;
}) {
  return (
    <span
      className={`grid size-11 shrink-0 place-items-center rounded-lg text-center leading-tight ${COURSE_TONES[tone]}`}
    >
      <span className="text-[11px] font-semibold">{top}</span>
      {bottom && <span className="text-sm font-bold">{bottom}</span>}
    </span>
  );
}

/**
 * A course code as plain text («IT101»): a label beside the name, not a coloured tile. The
 * student's screens use it (owner, 2026-10-29: tiles, stripes and pills on every row read as a
 * template); staff lists keep CodeTile.
 */
export function CourseCode({ code, className = "" }: { code: string; className?: string }) {
  return (
    <bdi dir="ltr" className={`font-mono text-xs ${className}`}>
      {code}
    </bdi>
  );
}

/** Splits "IT101" into ["IT", "101"] for CodeTile. */
export function splitCode(code: string): [string, string] {
  const match = /^([A-Za-z]+)(.*)$/.exec(code);
  return match ? [match[1] ?? code, match[2] ?? ""] : [code, ""];
}

export const STATUS_LABELS: Record<string, string> = {
  validated: "جاهزة للاعتماد",
  has_errors: "بها أخطاء",
  committed: "معتمدة",
  published: "منشورة",
  unpublished: "أُلغي نشرها",
  rejected: "مرفوضة",
  pending: "معلّق",
  approved: "مقبول",
  pass: "ناجح",
  fail: "راسب",
  absent: "غائب",
  withdrawn: "منسحب",
  incomplete: "غير مكتمل",
  draft: "مسودة",
  superseded: "مستبدلة",
  open: "مفتوحة",
  decided: "صدر قرار",
  closed: "مغلقة",
  new: "جديد",
  converted: "حُوّل إلى حالة",
  dismissed: "رُفض",
};

/** iOS-style on/off switch (boards SystemAdminSettings, ResultSettings). 44px touch height. */
export function Switch({
  checked,
  onChange,
  label,
  disabled,
}: {
  checked: boolean;
  onChange: (value: boolean) => void;
  label: string;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className="inline-grid min-h-11 shrink-0 place-items-center disabled:opacity-60"
    >
      <span
        className={`relative block h-7 w-12 rounded-full transition-colors ${checked ? "bg-success" : "bg-control-off"}`}
      >
        <span
          // Logical sides: in Arabic the switch mirrors, «on» moves toward the left.
          className={`absolute top-0.5 size-6 rounded-full bg-white shadow-sm transition-all ${checked ? "start-[22px]" : "start-0.5"}`}
        />
      </span>
    </button>
  );
}

/** A sideways-scrolling area (wide tables on phones). Focusable and named, so keyboard users
 *  can scroll it too (WCAG 2.1.1; axe "scrollable-region-focusable"). */
export function ScrollRegion({
  label,
  className = "",
  children,
}: {
  label: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <div
      role="region"
      aria-label={label}
      tabIndex={0}
      className={`overflow-x-auto rounded-[inherit] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary ${className}`}
    >
      {children}
    </div>
  );
}

/**
 * The large-screen layout (skill responsive-page §2a): the page's content beside a side
 * column — summary figures, help, related actions — so a wide screen is not a narrow
 * column in empty space. Phones show the side column after the content.
 */
export function WithSide({ side, children }: { side: ReactNode; children: ReactNode }) {
  return (
    <div className="lg:grid lg:grid-cols-[minmax(0,1fr)_18rem] lg:items-start lg:gap-6 xl:grid-cols-[minmax(0,1fr)_20rem]">
      <div className="min-w-0">{children}</div>
      <aside className="mt-6 space-y-4 lg:sticky lg:top-20 lg:mt-0">{side}</aside>
    </div>
  );
}

/** Figures for a side column: [label, value] rows in one card. */
export function SideFigures({ title, rows }: { title?: string; rows: [string, ReactNode][] }) {
  // Quiet rows under a heading inside the card, like the home screens' panels (mockups
  // 2026-10-29; docs/ui-profile.md: rows, not metric tiles).
  return (
    <Card className="divide-y divide-border-soft overflow-hidden">
      {title && (
        <h2 className="flex min-h-12 items-center px-4 pt-1 text-base font-bold text-text">
          {title}
        </h2>
      )}
      <dl className="divide-y divide-border-soft">
        {rows.map(([label, value]) => (
          <div key={label} className="flex items-center justify-between gap-3 px-4 py-2.5 text-sm">
            <dt className="text-text-muted">{label}</dt>
            <dd className="font-bold text-text">
              {typeof value === "number" ? <CountUp value={value} /> : value}
            </dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}

/** A loading placeholder (the only place a pulse is allowed: it says "still loading"). */
export function Skeleton({ className = "" }: { className?: string }) {
  // ui-allow: loading placeholder
  return <div className={`motion-safe:animate-pulse bg-surface-alt ${className}`} aria-hidden />;
}

/**
 * What a list shows besides its rows. An empty message only appears once every source has
 * loaded: before that it is a placeholder, and a failed source says so (with a retry) instead
 * of telling the person nothing is there. With rows already shown, a source still loading or
 * failed adds one line saying the list may be incomplete.
 */
export function ListStatus({
  hasItems,
  loading,
  failed,
  onRetry,
  empty,
}: {
  hasItems: boolean;
  loading: boolean;
  failed: boolean;
  onRetry?: () => void;
  empty: string;
}) {
  if (loading && hasItems) {
    // Rows are showing but a source is still on its way: say the list is not complete yet.
    return (
      <p role="status" aria-label="جارٍ التحميل" className="px-4 py-2.5 text-xs text-text-muted">
        جارٍ تحميل المزيد…
      </p>
    );
  }
  if (loading) {
    return (
      <div className="space-y-2 px-4 py-4" role="status" aria-label="جارٍ التحميل">
        <Skeleton className="h-3.5 w-2/3 rounded-sm" />
        <Skeleton className="h-3 w-1/2 rounded-sm" />
      </div>
    );
  }
  if (failed && !loading) {
    return (
      <p role="alert" className="flex items-center justify-between gap-3 px-4 py-3 text-sm">
        <span className="text-danger-strong">
          {hasItems ? "قد تنقص بعض العناصر: تعذّر تحميل جزء منها." : "تعذّر تحميل هذا القسم."}
        </span>
        {onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="tap-44 shrink-0 font-semibold text-primary hover:underline"
          >
            إعادة المحاولة
          </button>
        )}
      </p>
    );
  }
  if (hasItems) return null;
  return <p className="px-4 py-4 text-sm text-text-muted">{empty}</p>;
}

/** A page's actions as one quiet list (label, optional hint, chevron), not a row of equal tiles. */
export function ActionLinks({
  items,
  title,
  icon: Icon,
}: {
  items: { to: string; label: string; hint?: string }[];
  /** A heading inside the card, as the home screens' panels have (mockups 2026-10-29). */
  title?: string;
  icon?: LucideIcon;
}) {
  return (
    <Card className="divide-y divide-border-soft">
      {title && (
        <div className="flex min-h-12 items-center gap-2 px-4 pt-1">
          {Icon && (
            <Icon size={20} strokeWidth={1.75} aria-hidden className="shrink-0 text-primary" />
          )}
          <h2 className="text-base font-bold text-text">{title}</h2>
        </div>
      )}
      {items.map((a) => (
        <Link
          key={a.to}
          to={a.to}
          className="flex min-h-12 items-center gap-3 px-4 py-2.5 text-sm hover:bg-surface-alt"
        >
          <span className="min-w-0 flex-1">
            <b className="block text-text">{a.label}</b>
            {a.hint && <span className="block text-xs text-text-muted">{a.hint}</span>}
          </span>
          <ChevronLeft size={16} className="text-text-muted" aria-hidden />
        </Link>
      ))}
    </Card>
  );
}

/**
 * The one initials avatar (ui-profile: the only tinted circle allowed). Sizes follow the
 * lists that use it; `tone` only changes the colour pair.
 */
export function Avatar({
  text,
  size = "md",
  tone = "primary",
  photo,
}: {
  text: string;
  size?: "sm" | "md" | "lg" | "xl" | "2xl";
  tone?: "primary" | "danger" | "warning" | "neutral";
  /** The person's profile photo id (owner, 2026-10-30): shown instead of the initials; the
   *  initials come back if it cannot be loaded. */
  photo?: string | null;
}) {
  const [broken, setBroken] = useState(false);
  const sizes = {
    sm: "size-8 text-xs",
    md: "size-9 text-xs",
    lg: "size-11 text-sm",
    xl: "size-12 text-sm",
    "2xl": "size-14 text-lg",
  }[size];
  const tones = {
    primary: "bg-primary-soft text-primary-700",
    danger: "bg-danger-soft text-danger-strong",
    warning: "bg-warning-soft text-warning-strong",
    neutral: "bg-surface-alt text-text-muted",
  }[tone];
  if (photo && !broken)
    return (
      <img
        src={`/api/v1/photos/${photo}`}
        alt=""
        loading="lazy"
        onError={() => setBroken(true)}
        className={`shrink-0 rounded-full bg-surface-alt object-cover ${sizes}`}
      />
    );
  return (
    // ui-allow: initials avatar, the one shared component
    <span
      aria-hidden
      className={`grid shrink-0 place-items-center rounded-full font-semibold ${sizes} ${tones}`}
    >
      {text}
    </span>
  );
}

/**
 * A page's key figures as one flat list: label on one side, value on the other, status in
 * words (`note`, `tone`) instead of a coloured tile per number. Use instead of a row of
 * equal stat cards.
 */
export function Summary({
  title,
  rows,
  wide = false,
}: {
  title?: string;
  /** Two columns from `lg`, for a full-width block (an even number of rows). */
  wide?: boolean;
  rows: {
    label: string;
    value: ReactNode;
    note?: string;
    tone?: "good" | "warn" | "bad";
    to?: string;
  }[];
}) {
  const noteTone = {
    good: "text-success-strong",
    warn: "text-warning-strong",
    bad: "text-danger-strong",
  };
  return (
    <Card className="p-4">
      {title && <h2 className="mb-1 text-sm font-bold text-text">{title}</h2>}
      <dl
        className={
          wide
            ? "lg:grid lg:grid-cols-2 lg:gap-x-10 lg:[&>:nth-last-child(-n+2)]:border-b-0 [&>:last-child]:border-b-0"
            : "[&>:last-child]:border-b-0"
        }
      >
        {rows.map((r) => (
          <div
            key={r.label}
            className="flex items-baseline justify-between gap-3 border-b border-border-soft py-2.5"
          >
            <dt className="text-sm text-text-muted">{r.label}</dt>
            <dd className="flex flex-wrap items-baseline justify-end gap-x-2 text-end">
              <b className="text-base font-bold text-text">
                {typeof r.value === "number" ? <CountUp value={r.value} /> : r.value}
              </b>
              {r.note && (
                <span
                  className={`text-xs font-semibold ${r.tone ? noteTone[r.tone] : "text-text-muted"}`}
                >
                  {r.note}
                </span>
              )}
            </dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}

/** A short explanation for a side column (how this page works, who sees what). */
export function SideNote({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Card className="p-4 text-sm leading-6">
      <h2 className="font-semibold text-text">{title}</h2>
      <div className="mt-1 text-text-muted">{children}</div>
    </Card>
  );
}

/**
 * A list's filters and search. On large screens they stay under the top bar while the
 * list scrolls (owner 2026-09-29); phones keep them in the page flow. Once pinned, a band
 * of the page colour (drawn as shadows, so the layout never moves) hides the rows passing
 * beneath, with a line under it. Sticks within its parent: place it directly above the
 * list, in the same column.
 */
export function FilterBar({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
}) {
  const marker = useRef<HTMLDivElement>(null);
  const [stuck, setStuck] = useState(false);
  useEffect(() => {
    const el = marker.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    // The marker sits just above the bar; once it scrolls past the bar's pinned position
    // (56px top bar + 12px), the bar is pinned.
    const observer = new IntersectionObserver(
      ([entry]) => setStuck(!entry!.isIntersecting && entry!.boundingClientRect.top < 80),
      { rootMargin: "-68px 0px 0px 0px" },
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  return (
    <>
      <div ref={marker} aria-hidden="true" className="h-0" />
      <div
        data-stuck={stuck || undefined}
        className={`lg:sticky lg:top-[68px] lg:z-20 lg:data-stuck:bg-bg-subtle lg:data-stuck:shadow-[0_-12px_0_var(--color-bg-subtle),0_12px_0_var(--color-bg-subtle),0_13px_0_var(--color-border-soft)] ${className}`}
      >
        {children}
      </div>
    </>
  );
}
