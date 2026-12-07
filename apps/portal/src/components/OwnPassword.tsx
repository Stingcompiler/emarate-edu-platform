import { useMe } from "../lib/auth";
import { PasswordField } from "./ui";

/**
 * The signed-in admin types their own password again, before a deletion with everything or a
 * backup's download or restore. It names the account: on production (2026-12-06) every such
 * deletion was refused as «كلمة المرور غير صحيحة» while the same admin signed in at will — the
 * browser had another account's password saved for the site (the demo admin's, used before
 * the real one), or the keyboard was still Arabic after the name typed above. The hidden
 * field tells the browser's password manager which saved login this is.
 */
export function OwnPasswordField({
  value,
  onChange,
  hint,
}: {
  value: string;
  onChange: (value: string) => void;
  /** Why it is asked, before the account's name. */
  hint?: string;
}) {
  const email = useMe().data?.email ?? "";
  return (
    <>
      <input
        type="text"
        name="username"
        autoComplete="username"
        value={email}
        readOnly
        tabIndex={-1}
        aria-hidden="true"
        className="hidden"
      />
      <PasswordField
        label="كلمة مرورك في المنصة"
        hint={
          <>
            {hint} {email && "كلمة مرور الحساب الذي دخلت به الآن:"}{" "}
            <bdi dir="ltr" className="inline-block max-w-full font-semibold break-all">
              {email}
            </bdi>
          </>
        }
        name="password"
        autoComplete="current-password"
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
    </>
  );
}
