import { useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";
import { KeyRound, UserPlus } from "lucide-react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router";

import { InstallPopup } from "../components/InstallPopup";
import { AuthLayout, Button, Card, Field, Notice, PasswordField } from "../components/ui";
import { api } from "../lib/api";
import { useMe } from "../lib/auth";

/** Board: Login (phone). Desktop: the form beside the portal panel (AuthLayout, docs/06 §9). */
export function Login() {
  const me = useMe();
  const client = useQueryClient();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<{ tone: "danger" | "warning"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const next = safeNext(params.get("next"));

  useEffect(() => {
    document.title = "تسجيل الدخول — بوابة كلية الإمارات";
    void api.GET("/api/public/csrf"); // sets the csrftoken cookie
  }, []);

  if (me.data) return <Navigate to={next} replace />;

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const { data, error, response } = await api.POST("/api/v1/auth/login", {
        body: { identifier: identifier.trim(), password },
      });
      if (data) {
        client.clear(); // nothing cached from another account survives a sign-in (S1)
        client.setQueryData(["me"], data);
        navigate(next, { replace: true });
        return;
      }
      if (response.status === 403) {
        setError({
          tone: "warning",
          text: "حسابك بانتظار اعتماد مدير القسم. سنرسل لك بريدًا عند الاعتماد.",
        });
      } else if (response.status === 429) {
        // Too many sign-ins from one network in a minute (a lab), or the account's own lock.
        setError(
          (error as { code?: string } | undefined)?.code === "throttled"
            ? {
                tone: "warning",
                text: "يدخل كثيرون من هذه الشبكة الآن. انتظر دقيقة ثم أعد المحاولة.",
              }
            : { tone: "danger", text: "محاولات كثيرة خاطئة. انتظر 15 دقيقة ثم أعد المحاولة." },
        );
      } else if (response.status >= 500) {
        setError({ tone: "warning", text: "البوابة لا تستجيب الآن. أعد المحاولة بعد قليل." });
      } else {
        setError({ tone: "danger", text: "رقم النظام أو البريد أو كلمة المرور غير صحيحة." });
      }
    } catch {
      setError({
        tone: "warning",
        text: "تعذّر الاتصال. تحقق من الإنترنت ثم أعد المحاولة.",
      });
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthLayout
      applicants
      title="تسجيل الدخول"
      subtitle="للطلاب برقم النظام، وللأساتذة والموظفين بالبريد الإلكتروني"
    >
      {/* Owner, 2026-12-02: «زحمة بيانات… رتّب العناصر، وزر نسيت كلمة المرور أوضح». One task per
          block: sign in (the reset link right under the password), then the account for a
          student who has none, then the applicants' way in. */}
      <form onSubmit={submit} noValidate>
        <Card>
          <Field
            label="رقم النظام أو البريد"
            name="username"
            autoComplete="username"
            dir="ltr"
            className="text-end"
            placeholder="202600042"
            value={identifier}
            onChange={(e) => setIdentifier(e.target.value)}
            required
            autoFocus
          />
          <PasswordField
            label="كلمة المرور"
            name="password"
            autoComplete="current-password"
            dir="ltr"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
        </Card>
        <div className="mt-2 flex justify-end">
          <Link
            to="/forgot-password"
            className="tap-44 inline-flex items-center gap-1.5 rounded-md px-2 text-sm font-semibold text-primary hover:bg-primary-soft hover:underline"
          >
            <KeyRound size={16} aria-hidden />
            نسيت كلمة المرور؟
          </Link>
        </div>
        {error && (
          <div className="mt-3">
            <Notice tone={error.tone}>{error.text}</Notice>
          </div>
        )}
        <Button
          type="submit"
          className="mt-4 w-full"
          disabled={busy || !identifier || !password}
          why="أدخل رقم النظام أو البريد وكلمة المرور"
        >
          {busy ? "جارٍ الدخول…" : "تسجيل الدخول"}
        </Button>
      </form>

      {/* A student with a system number and no account yet (owner's reference, 2026-12-16);
          applicants have their own way in beside the card (AuthLayout). */}
      <div className="mt-8 border-t border-border-soft pt-6 text-center">
        <p className="text-sm text-text-muted">طالب جديد ولديك رقم نظام؟</p>
        <Link
          to="/register"
          className="mt-1 inline-flex min-h-11 items-center gap-2 rounded-md px-3 text-sm font-bold text-primary hover:bg-primary-soft hover:underline"
        >
          <UserPlus size={16} aria-hidden />
          أنشئ حساب البوابة برقم النظام
        </Link>
      </div>
      <InstallPopup />
    </AuthLayout>
  );
}

/** Only same-site paths are honoured after login (no open redirects). */
export function safeNext(value: string | null): string {
  if (!value || !value.startsWith("/")) return "/";
  // "/\\evil.com" and "//evil.com" resolve to another site; keep only same-origin paths.
  try {
    const url = new URL(value, window.location.origin);
    if (url.origin !== window.location.origin) return "/";
    return url.pathname + url.search + url.hash;
  } catch {
    return "/";
  }
}
