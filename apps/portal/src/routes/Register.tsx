import { useQuery } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";
import { Link } from "react-router";

import {
  AuthLayout,
  Button,
  Card,
  Field,
  Notice,
  problemMessage,
  PasswordField,
  TextArea,
} from "../components/ui";
import { api } from "../lib/api";
import { type Choice, ChoiceField } from "../components/Select";
import { OtpInput } from "../components/OtpInput";

type Step = "details" | "code" | "password" | "done" | "taken" | "reported";
type DetailField = "university_number" | "full_name" | "program" | "email";

/** Seconds before the code may be asked for again. */
const RESEND_AFTER = 60;

/**
 * Student self-registration (docs/05 §8.1): record match → email code → password.
 * The match is the university number, the programme (picked from the list) and the name
 * (owner, 2026-11-07); a detail that does not match is named under its field at once
 * (owner, 2026-12-06), so the code step is reached only when a code was really sent.
 * A record that already has an account offers to report it.
 * No dedicated board: follows the Login and AuthReset boards in the auth card.
 */
export function Register() {
  const [step, setStep] = useState<Step>("details");
  const [requestId, setRequestId] = useState("");
  const [number, setNumber] = useState("");
  const [name, setName] = useState("");
  const [program, setProgram] = useState("");
  const [note, setNote] = useState("");
  // The account on the record is still waiting for the department (often the student's own).
  const [waiting, setWaiting] = useState(false);
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [status, setStatus] = useState<"active" | "pending_approval" | "moved" | "move_pending">(
    "active",
  );
  const [error, setError] = useState("");
  const [fieldErrors, setFieldErrors] = useState<Partial<Record<DetailField, string>>>({});
  const [busy, setBusy] = useState(false);
  // Counts down to zero, then the code may be sent again.
  const [wait, setWait] = useState(0);
  const [resent, setResent] = useState(false);

  const programs = useQuery({
    queryKey: ["public", "registration-programs"],
    // Open programmes and any that still has students on file, paused or not.
    queryFn: async () => (await api.GET("/api/public/registration/programs")).data ?? [],
    staleTime: 5 * 60_000,
  });
  const choices: Choice[] = (programs.data ?? []).map((p) => ({
    value: p.code,
    label: p.name_ar,
    hint: p.name_en,
    group: p.department_name,
    badge: p.degree_label,
  }));

  useEffect(() => {
    document.title = "إنشاء حساب طالب — بوابة كلية الإمارات";
    void api.GET("/api/public/csrf");
  }, []);

  useEffect(() => {
    if (wait <= 0) return;
    const timer = window.setTimeout(() => setWait((s) => s - 1), 1000);
    return () => window.clearTimeout(timer);
  }, [wait]);

  async function run(action: () => Promise<string | null>) {
    setBusy(true);
    setError("");
    const failure = await action();
    setBusy(false);
    if (failure) setError(failure);
  }

  const details = () => ({
    university_number: number.trim(),
    full_name: name.trim(),
    program,
    email: email.trim(),
  });

  /** Asks for a code; a detail the college records do not match is named under its field. */
  async function send(): Promise<string | null> {
    setFieldErrors({});
    const { data, error } = await api.POST("/api/public/registration/start", {
      body: details(),
    });
    const problem = error as { code?: string; errors?: Record<string, string[]> } | undefined;
    if (problem?.code === "already_registered" || problem?.code === "pending_approval") {
      setWaiting(problem.code === "pending_approval");
      setStep("taken");
      return null;
    }
    if (!data) {
      const named: Partial<Record<DetailField, string>> = {};
      for (const field of ["university_number", "full_name", "program", "email"] as const) {
        const message = problem?.errors?.[field]?.[0];
        if (message) named[field] = message;
      }
      setFieldErrors(named);
      setStep("details");
      // Named under its field: no second copy above the button.
      return Object.keys(named).length ? null : problemMessage(error);
    }
    setRequestId(data.request_id);
    setCode("");
    setWait(RESEND_AFTER);
    setStep("code");
    return null;
  }

  const start = (e: FormEvent) => {
    e.preventDefault();
    setResent(false);
    void run(send);
  };

  const resend = () => {
    void run(async () => {
      const failure = await send();
      setResent(!failure);
      return failure;
    });
  };

  const clearError = (field: DetailField) =>
    setFieldErrors((current) => (current[field] ? { ...current, [field]: undefined } : current));

  const verify = (e: FormEvent) => {
    e.preventDefault();
    void run(async () => {
      const { data, error } = await api.POST("/api/public/registration/verify", {
        body: { request_id: requestId, code: code.trim() },
      });
      if (!data) return "الرمز غير صحيح أو انتهت صلاحيته.";
      void error;
      setStep("password");
      return null;
    });
  };

  const complete = (e: FormEvent) => {
    e.preventDefault();
    void run(async () => {
      const { data, error } = await api.POST("/api/public/registration/complete", {
        body: { request_id: requestId, password },
      });
      if (!data) return problemMessage(error);
      setStatus(data.status);
      setStep("done");
      return null;
    });
  };

  const report = (e: FormEvent) => {
    e.preventDefault();
    void run(async () => {
      const { data, error } = await api.POST("/api/public/registration/report", {
        body: { ...details(), note: note.trim() },
      });
      if (!data) return problemMessage(error);
      setStep("reported");
      return null;
    });
  };

  if (step === "reported") {
    return (
      <AuthLayout title="وصل بلاغك">
        <Notice tone="success">
          سيراجعه قسمك ويردّ عليك على <bdi>{email}</bdi>. قد يُطلب منك الحضور بإثبات هويتك. إن ثبت
          أن الحساب ليس لك يُوقف، وتنشئ حسابك من جديد.
        </Notice>
        <Link to="/login" className="mt-4 block">
          <Button variant="secondary" className="w-full">
            العودة إلى الدخول
          </Button>
        </Link>
      </AuthLayout>
    );
  }

  if (step === "taken") {
    return (
      <AuthLayout
        title={waiting ? "حساب بانتظار الاعتماد" : "هذا الرقم مسجَّل بحساب"}
        subtitle={`رقم النظام \u2066${number.trim()}\u2069`}
      >
        <form onSubmit={report} className="space-y-4">
          {waiting ? (
            <Notice tone="info">
              على هذا الرقم حساب ينتظر اعتماد قسمك. إن كنت أنشأته فلا تفعل شيئًا: يصلك بريد عند
              الاعتماد. وإن لم تنشئه فأبلغ قسمك ليتحقق ويوقفه.
            </Notice>
          ) : (
            <Notice tone="warning">
              أُنشئ حساب على هذا الرقم من قبل. إن كنت أنشأته فادخل إليه أو استعد كلمة المرور. وإن لم
              تنشئه فأبلغ قسمك ليتحقق ويوقفه.
            </Notice>
          )}
          <div className={waiting ? "hidden" : "grid grid-cols-2 gap-2"}>
            <Link to="/login">
              <Button variant="secondary" className="w-full">
                الدخول
              </Button>
            </Link>
            <Link to="/forgot-password">
              <Button variant="secondary" className="w-full">
                نسيت كلمة المرور
              </Button>
            </Link>
          </div>
          <Card>
            <Field
              label="بريدك للتواصل"
              type="email"
              dir="ltr"
              className="text-end"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              autoComplete="email"
            />
            <TextArea
              label="ملاحظة للقسم (اختياري)"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              maxLength={1000}
              placeholder="مثلًا: لم أنشئ حسابًا، وأظن زميلًا استخدم بياناتي."
            />
          </Card>
          {error && <Notice>{error}</Notice>}
          <Button type="submit" className="w-full" disabled={busy}>
            {busy ? "لحظة…" : "ليس حسابي — أبلّغ عن انتحال"}
          </Button>
          <button
            type="button"
            onClick={() => {
              setError("");
              setStep("details");
            }}
            className="block w-full text-center text-sm text-text-muted"
          >
            رجوع لتعديل البيانات
          </button>
        </form>
      </AuthLayout>
    );
  }

  if (step === "done") {
    return (
      <AuthLayout
        title={
          status === "moved"
            ? "انتقل حسابك إلى برنامجك الجديد"
            : status === "move_pending"
              ? "طلب نقل حسابك بانتظار الاعتماد"
              : status === "active"
                ? "تم إنشاء حسابك"
                : "حسابك بانتظار الاعتماد"
        }
      >
        <Notice
          tone={status === "pending_approval" || status === "move_pending" ? "info" : "success"}
        >
          {status === "moved"
            ? // A graduate's own account now holds the new record (owner, 2026-11-08).
              "ادخل برقم النظام الجديد أو ببريدك، وبكلمة المرور التي اخترتها الآن. سجل مرحلتك السابقة محفوظ لدى الكلية."
            : status === "move_pending"
              ? // The account itself works meanwhile (review 2026-11-10: the page used to say
                // «حسابك بانتظار الاعتماد», as for a new account).
                "سيراجع قسمك نقل حسابك إلى برنامجك الجديد، وسنرسل لك بريدًا عند الاعتماد. حتى ذلك يعمل حسابك كما هو: ادخل ببريدك أو برقم النظام السابق، وبكلمة المرور التي اخترتها الآن."
              : status === "active"
                ? "يمكنك الدخول الآن برقم النظام أو بريدك."
                : "سيعتمد مدير قسمك الحساب قريبًا، وسنرسل لك بريدًا عند الاعتماد."}
        </Notice>
        <Link to="/login" className="mt-4 block">
          <Button className="w-full">الذهاب إلى الدخول</Button>
        </Link>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout
      title="إنشاء حساب طالب"
      subtitle={
        step === "details"
          ? "لطلاب الكلية المقيدين: أدخل بياناتك كما في سجل الكلية"
          : step === "code"
            ? `أرسلنا رمزًا من 6 أرقام إلى ${email}`
            : "اختر كلمة مرور لحسابك"
      }
    >
      <form
        onSubmit={step === "details" ? start : step === "code" ? verify : complete}
        className="space-y-4"
      >
        <Card>
          {step === "details" && (
            <>
              <ChoiceField
                label="التخصص"
                value={program}
                onChange={(value) => {
                  setProgram(value);
                  clearError("program");
                }}
                options={choices}
                loading={programs.isPending}
                placeholder="اختر تخصصك"
                searchPlaceholder="ابحث باسم التخصص أو القسم"
                empty="لا تخصص بهذا الاسم"
                required
                autoFocus
                error={fieldErrors.program}
              />
              <Field
                label="رقم النظام"
                dir="ltr"
                className="text-end"
                value={number}
                onChange={(e) => {
                  setNumber(e.target.value);
                  clearError("university_number");
                }}
                required
                error={fieldErrors.university_number}
              />
              <Field
                label="الاسم الرباعي"
                value={name}
                onChange={(e) => {
                  setName(e.target.value);
                  clearError("full_name");
                }}
                required
                autoComplete="name"
                error={fieldErrors.full_name}
              />
              <Field
                label="البريد الإلكتروني"
                type="email"
                dir="ltr"
                className="text-end"
                value={email}
                onChange={(e) => {
                  setEmail(e.target.value);
                  clearError("email");
                }}
                required
                autoComplete="email"
                error={fieldErrors.email}
              />
            </>
          )}
          {step === "code" && (
            <OtpInput
              label="رمز التحقق"
              hint="6 أرقام وصلت إلى بريدك"
              value={code}
              onChange={setCode}
              required
              autoFocus
            />
          )}
          {step === "password" && (
            <PasswordField
              label="كلمة المرور"
              autoComplete="new-password"
              dir="ltr"
              hint="8 أحرف على الأقل، ولا تكون شائعة أو مطابقة لبريدك."
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              autoFocus
            />
          )}
        </Card>
        {step === "details" && (
          <p className="px-1 text-xs leading-relaxed text-text-muted">
            نتحقق من رقم النظام والتخصص والاسم كما في سجل الكلية، ونخبرك فورًا إن لم يطابق أحدها،
            ثم يصلك رمز على البريد. استخدم بريد الكلية ليُفعَّل حسابك فورًا.
          </p>
        )}
        {step === "code" && (
          <p className="px-1 text-xs leading-relaxed text-text-muted">
            بياناتك طابقت سجل الكلية وأُرسل الرمز. قد يتأخر دقيقة أو اثنتين؛ وإن لم تجده فانظر في
            مجلد الرسائل غير المرغوب فيها (Spam).
          </p>
        )}
        {resent && step === "code" && !error && (
          <Notice tone="success">أرسلنا رمزًا جديدًا. استعمل آخر رمز وصلك.</Notice>
        )}
        {error && <Notice>{error}</Notice>}
        <Button type="submit" className="w-full" disabled={busy}>
          {busy ? "لحظة…" : step === "password" ? "إنشاء الحساب" : "متابعة"}
        </Button>
        {step === "code" && (
          <div className="grid grid-cols-2 gap-2">
            <Button type="button" variant="secondary" disabled={busy || wait > 0} onClick={resend}>
              {wait > 0 ? `إعادة الإرسال بعد ${wait} ث` : "إعادة إرسال الرمز"}
            </Button>
            <Button
              type="button"
              variant="secondary"
              disabled={busy}
              onClick={() => {
                setError("");
                setResent(false);
                setStep("details");
              }}
            >
              تعديل البريد
            </Button>
          </div>
        )}
        <Link to="/login" className="block text-center text-sm text-text-muted">
          لديك حساب؟ الدخول
        </Link>
        {step === "details" && (
          <p className="border-t border-border-soft pt-4 text-center text-sm text-text-muted">
            تريد الالتحاق بالكلية؟{" "}
            <Link to="/apply" className="font-semibold text-primary">
              قدّم من هنا
            </Link>{" "}
            — بلا حساب.
          </p>
        )}
      </form>
    </AuthLayout>
  );
}
