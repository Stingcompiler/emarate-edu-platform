import { Download, Share, SquarePlus } from "lucide-react";
import { useId, useRef, useState } from "react";

import { install, useInstallOffer } from "../lib/install";
import { isIOS, isStandalone } from "../lib/push";
import { useSiteLogo } from "../lib/site";
import { Button } from "./ui";
import { useDialogFocus } from "./useDialogFocus";

// Closed once, it stays closed until the page is loaded again (owner, 2026-12-02: «يظهر عند كل
// إعادة تحميل للصفحة»): signing in after «ليس الآن» does not ask again on the home screen.
let closedThisLoad = false;

/** Asks a visitor to install the portal as an app, on the sign-in and home screens (owner,
 * 2026-12-02). Shown when the browser offers the install (Chrome, Edge, Samsung Internet; the
 * offer is kept from the start in lib/install.ts), or on an iPhone, where installing is done by
 * hand from Safari's share menu. Never inside the installed app. */
export function InstallPopup() {
  const { offer, installed } = useInstallOffer();
  const [closed, setClosed] = useState(closedThisLoad);
  const ios = isIOS();
  // Not for a browser driven by a program (the end-to-end tests): it cannot install, and the
  // sheet would cover the sign-in form. The popup itself is tested in InstallPopup.test.tsx.
  const open =
    !closed && !installed && !navigator.webdriver && !isStandalone() && (offer !== null || ios);
  if (!open) return null;
  const close = () => {
    closedThisLoad = true;
    setClosed(true);
  };
  return <Panel ios={ios && offer === null} onClose={close} />;
}

function Panel({ ios, onClose }: { ios: boolean; onClose: () => void }) {
  const panel = useRef<HTMLDivElement>(null);
  const title = useId();
  const logo = useSiteLogo();
  useDialogFocus(true, panel, onClose);
  return (
    <div className="fixed inset-0 z-[70] flex items-end justify-center lg:items-center">
      <div
        aria-hidden="true"
        className="motion-backdrop absolute inset-0 bg-black/40"
        onClick={onClose}
      />
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-labelledby={title}
        className="motion-sheet relative max-h-[90dvh] w-full max-w-md overflow-y-auto rounded-t-3xl bg-surface p-5 pb-[max(1.25rem,env(safe-area-inset-bottom))] text-center shadow-xl lg:rounded-2xl lg:pb-5"
      >
        <img
          src={logo}
          alt=""
          width={64}
          height={64}
          className="mx-auto size-16 rounded-full bg-white object-contain shadow-sm"
        />
        <h2 id={title} className="mt-3 text-lg font-bold text-text">
          ثبّت تطبيق بوابة الكلية
        </h2>
        <p className="mt-1 text-sm leading-relaxed text-text-muted">
          يفتح بأيقونته من الشاشة الرئيسية، وتصلك الإشعارات فورًا، ويعمل مع الاتصال الضعيف.
        </p>
        {ios ? (
          <>
            <ol className="mt-4 space-y-2 text-start text-sm text-text">
              <li className="flex items-center gap-2 rounded-xl bg-surface-alt px-3 py-2.5">
                <Share size={18} className="shrink-0 text-primary" aria-hidden />
                اضغط زر المشاركة في Safari أسفل الشاشة.
              </li>
              <li className="flex items-center gap-2 rounded-xl bg-surface-alt px-3 py-2.5">
                <SquarePlus size={18} className="shrink-0 text-primary" aria-hidden />
                اختر «إضافة إلى الشاشة الرئيسية» ثم «إضافة».
              </li>
            </ol>
            <Button className="mt-5 min-h-11 w-full" onClick={onClose}>
              حسنًا
            </Button>
          </>
        ) : (
          // Like FormDialog: on a phone the action on top, on a wide screen side by side.
          <div className="mt-5 flex flex-col-reverse gap-2 sm:flex-row">
            <Button variant="secondary" className="min-h-11 flex-1" onClick={onClose}>
              ليس الآن
            </Button>
            <Button
              className="min-h-11 flex-1"
              onClick={() => {
                void install();
                onClose();
              }}
            >
              <Download size={18} aria-hidden />
              تثبيت
            </Button>
          </div>
        )}
      </div>
    </div>
  );
}
