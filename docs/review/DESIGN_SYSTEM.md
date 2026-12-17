# نظام التصميم كما هو — DESIGN_SYSTEM.md

> نظام التصميم موجود وموثّق في `docs/06-design-system.md` و`docs/ui-profile.md`، وتفرضه CI عبر
> `scripts/lint-ui.sh`. هذا المستند يلخّصه كما هو في الكود يوم 2026-12-16، ثم يدقّق الواجهة مقابله.
> لا إعادة تصميم: الإصلاحات أدناه لا تغيّر الشكل، إلا ما وُسم «قرار».

## 1. أين يعيش

- `packages/ui` يحوي CSS فقط: `theme.css` (المقاييس الخام)، `tokens.css` (رموز الأدوار والأوضاع)، `motion.css` (الحركة). التطبيقان يستوردانه بـ `@import "@ecst/ui/theme.css"`.
- مكوّنات React في `apps/portal/src/components/` (أهمها `ui.tsx`، `dashboard.tsx`، `DataTable.tsx`، `motion.tsx`).
- مكوّنات الموقع العام (Astro) في `apps/landing/src/components`.
- ملاحظة: `docs/06` §11 ما زال يقول إن المكوّنات في `packages/ui/src/components`، وهذا لم يعد صحيحًا.

## 2. الرموز (Tokens)

| الفئة | ما هو موجود |
|---|---|
| الألوان الخام (`theme.css`) | `primary-50…900` (الأزرق، 500 = #2d64a7)، `accent-*` (العنابي)، `navy-*`، المحايدة `n0…n900`، الدلالية `success/warning/danger/info/neutral/pending` بدرجتي `-soft` و`-strong`، و`whatsapp` |
| رموز الأدوار (`tokens.css`) | `--bg`، `--bg-subtle`، `--surface`، `--surface-alt`، `--border`، `--border-soft`، `--text`، `--text-muted`، `--text-inverse`، `--primary(-hover/-soft)`، `--on-primary`، `--accent(-hover/-soft)`، `--header-bg`، `--focus-ring`، `--scrim`، `--glass-mix`، `--shadow-ink`، `--card-edge`؛ تتحول إلى أدوات Tailwind (`bg-surface`، `text-text-muted`…) |
| الأوضاع | فاتح (الافتراضي)، دافئ (`data-theme="warm"`)، داكن (`data-theme="dark"` أو إعداد النظام) |
| الخط | IBM Plex Sans Arabic في كل مكان؛ Noto Kufi لعناوين الموقع العام ≥ 1.5rem فقط؛ Plex Mono للأرقام والرموز؛ ارتفاع السطر ≥ 1.6؛ النص الثانوي ≥ 12px (11px للشارات فقط) |
| المسافات والكثافة | مقياس Tailwind (4px)؛ كثافة القوائم من `--d-row` و`--d-pad` و`--d-gap` (مضغوطة من 1024px) |
| الزوايا | `sm` 6px، `md` 12px (الحقول والأزرار والصفوف)، `lg` 20px (البطاقات والحوارات فقط)، `full` |
| الظلال | `sm`، `md`، `lg`، `soft` — كلها ملوّنة عبر `--shadow-ink` حسب الوضع |
| الحركة | `--ease-out` و`--dur-1…4` (150/250/400/700ms) وأصناف `motion-*`؛ تتوقف كلها مع «تقليل الحركة» |
| أدوات مساعدة | `card-soft`، `glass-bar`، `glass-pop`، `glass-header`، `scrim`، `tile-tints`، `tap-44` (مساحة لمس 44px دون تغيير الشكل)، `.num` (أرقام جدولية من اليسار لليمين) |

## 3. المكوّنات الأساسية

| المكوّن | الحالات والصيغ |
|---|---|
| `Button` | primary / secondary / ghost / danger؛ ارتفاع 44px؛ معطّل بشفافية 60%؛ `why` يشرح سبب التعطيل؛ لا صيغة حجم ولا حالة انتظار |
| `Chip`، `QuietTab`، `Switch`، `Segmented` | حالة نشطة؛ 44px على الهاتف و36px من lg |
| `Card` | `card-soft`، أو `framed` للجداول |
| `Field`، `SelectField`، `TextArea`، `PasswordField`، `Labeled`، `Select` | صفوف مجمّعة بعناوين ظاهرة، خطأ/تلميح، علامة الإلزام؛ `Select` قائمة مخصصة تصير لوحًا سفليًا على الهاتف |
| `Notice`، `StatusBadge`، `EmptyState`، `Skeleton`، `ListStatus`، `QueryErrorBanner`، `Toast` | تحميل / تحميل جزئي / فشل مع إعادة المحاولة / فارغ |
| `Confirm`، `FormDialog` | حوار على الشاشة الكبيرة، لوح سفلي على الهاتف |
| `DataTable`، `Pager`، `FilterBar`، `ActionLinks`، `Summary`، `SideFigures` | الجدول من lg فقط؛ الصفحة تقدّم قائمة بطاقات للهاتف |
| `Panel`، `NextStepCard`، `QuickLinks`، `AppShell`/`PortalShell` | هيكل البوابة: شريط علوي وشريط جانبي 264px على الكبير، وأشرطة تبويب سفلية على الهاتف |

## 4. ما وُجد سليمًا

- كل الصفحات تُحمَّل عند الطلب (lazy).
- قيم السياق (Context) مستقرة.
- لا أدوات اتجاه فيزيائية (`pl-`/`mr-`…) تكسر RTL.
- كل صورة لها `alt`.
- كل جدول له بديل على الهاتف أو منطقة تمرير مسمّاة.
- لا أزرار أيقونات بلا اسم.
- رؤوس التخزين المؤقت الطويل مضبوطة للملفات المبنية.

## 5. نتائج التدقيق (التفاصيل في REVIEW_REPORT.md، المستوى 4)

| المعرّف | الخطورة | الملاحظة | الحالة بعد الإصلاح (2026-12-16) |
|---|---|---|---|
| L4-001 | متوسط | نص التلميح في الحقول غير مقروء في الوضع الداكن | أُصلح (`git log --grep L4-001`) |
| L4-002 | متوسط | أصناف حجم ميتة على الأزرار | قرار |
| L4-003 | متوسط | أهداف لمس أصغر من 44px على الهاتف | أُصلح (`git log --grep L4-003`) |
| L4-004 | متوسط | زوايا خارج المقياس | أُصلح كله (`git log --grep L4-004`)؛ المالك وافق على `rounded-2xl` وبطاقات الموقع العام (2026-12-17)، و`lint:ui` يمنع العودة |
| L4-005 | منخفض | ظلال Tailwind الافتراضية تتجاهل لون الظل الموحد | قرار |
| L4-006 | متوسط | تباين المفتاح المطفأ وعلامة «لا» | قرار |
| L4-007 | متوسط | صفحات تقارير فارغة أثناء التحميل وعند الخطأ | أُصلح (`git log --grep L4-007`) |
| L4-008 | منخفض | أزرار حفظ يمكن ضغطها مرتين | أُصلح (`git log --grep L4-008`) |
| L4-009 | منخفض | تسميات مختلفة للشيء نفسه | أُصلح بعد موافقة المالك (`git log --grep L4-009`؛ المصطلحات في `docs/06-design-system.md` §8.1) |
| L4-010 | منخفض | ألوان مكتوبة مباشرة | قرار |
| L4-011 | منخفض | رموز ميتة | أُصلح (`git log --grep L4-011`) |
| L4-012 | منخفض | وثيقة التصميم تشير إلى مكان قديم للمكوّنات | أُصلح (`git log --grep L4-012`) |
