# نظام التصميم — Design System

> إصدار 1.0 — 2026-09-27. يُبنى على `brand/brand-identity.md` (الألوان المقاسة من الشعار) ويُنفَّذ في `packages/ui`. مرجع كل صفحة في `07-pages-spec.md`.

---

## 1. المبادئ

1. **الأبيض أساس، الأزرق تفاعل، الكحلي بنية، الأحمر تأكيد نادر.**
2. **الوضوح قبل الزخرفة:** أسطح مسطحة، ظلال خفيفة، لا تدرجات.
2b. **الهاتف أولًا للطالب والأستاذ، بملمس iOS** (تبويبات سفلية، Sheets، عناوين كبيرة)؛ سطح المكتب يتوسع منه. الوضع الداكن مواطن من الدرجة الأولى.
3. **RTL أولًا، LTR مكافئ:** خصائص منطقية فقط (`inline-start/end`).
4. **الحالة مرئية دائمًا:** كل كيان له شارة حالة بلون دلالي ثابت عبر النظام.
5. **الوصولية شرط:** WCAG AA للتباين، تنقل بلوحة المفاتيح، `aria` للمكوّنات المركّبة.
6. **Tokens لا قيم:** لا لون ولا مسافة مكتوبة يدويًا في المكوّنات.

---

## 2. نظام الألوان

### 2.1 سلالم الهوية (من الشعار)

| السلّم | 50 | 100 | 200 | 300 | 400 | **500** | 600 | 700 | 800 | 900 |
|---|---|---|---|---|---|---|---|---|---|---|
| **primary** (أزرق المدارات) | #F2F5F9 | #E5ECF4 | #C4D3E6 | #96B1D3 | #618ABD | **#2D64A7** | #26558D | #1F4674 | #18375B | #122842 |
| **accent** (أحمر الكرات) | #FAF1F3 | #F5E4E8 | #E8C1CA | #D792A1 | #C35B72 | **#B02544** | #951F39 | #7B192F | #601425 | #460E1B |
| **navy** (كحلي النص) | #F1F2F3 | #E4E5E8 | #C0C3CB | #8F95A3 | #576075 | **#1F2B47** | #1A243C | #151E31 | #111727 | #0C111C |

### 2.2 المحايدات (رماديات بميل كحلي — تُشتق من navy)

| الرمز | القيمة | الاستخدام |
|---|---|---|
| n0 | #FFFFFF | الخلفية والأسطح |
| n50 | #F7F8FA | خلفية الصفحة خلف البطاقات، صفوف الجدول المتناوبة |
| n100 | #EEF0F3 | أسطح ثانوية، خلفيات الحقول المعطلة |
| n200 | #DCDFE5 | حدود خفيفة، فواصل |
| n300 | #C0C3CB | حدود الحقول |
| n400 | #8F95A3 | نص مساعد، أيقونات غير نشطة (4.0:1 — للنص الكبير/الأيقونات فقط) |
| n500 | #576075 | نص ثانوي (7.6:1) |
| n600 | #3B4459 | نص أساسي بديل |
| n800 | #1F2B47 | نص أساسي، عناوين |
| n900 | #111318 | نص عالي التباين، الصقر |

### 2.3 الدلالية

| الرمز | الأساس | فاتح (خلفية) | داكن (نص على الفاتح) | الاستخدام |
|---|---|---|---|---|
| success | #1E7F4F | #E6F4EC | #14603A | مقبول، منشور، ناجح، فعّال |
| warning | #B7791F | #FBF3E3 | #8A5A14 | بانتظار، ناقص، يقترب الموعد |
| danger | #C0392B | #FBE9E7 | #922B20 | مرفوض، راسب، منتهٍ، حذف — **يختلف عن accent عمدًا** |
| info | #2D64A7 | #E5ECF4 | #1F4674 | مُقدَّم، قيد المراجعة، معلومة |
| neutral | #576075 | #EEF0F3 | #3B4459 | مسودة، مؤرشف، مغلق |
| accent-tag | #B02544 | #F5E4E8 | #7B192F | مميز، جديد، مثبّت |

### 2.4 ألوان الحالات (ثابتة عبر النظام — `StatusBadge`)

| الحالة | اللون |
|---|---|
| draft, archived, closed, ended, retired | neutral |
| submitted, under_review, in_progress, scheduled, published(إعلان), live | info |
| pending_approval, waiting_for_user, missing_documents, waitlisted, pending, has_errors, suggested | warning |
| accepted, approved, active, registered, activated, committed, published(نتيجة), passed, resolved, decided | success |
| rejected, failed, expired, invalidated, suspended, cancelled, dismissed, withdrawn | danger |
| featured, pinned, new | accent-tag |

### 2.5 الرسوم البيانية

- **فئوي (حتى 6 سلاسل):** primary #2D64A7 · accent #B02544 · teal #0F8B8D · amber #D98E04 · violet #6A4C93 · slate #576075.
- **تسلسلي:** primary 100→700. **متباين:** accent 500 → n100 → primary 500.
- المحاور والشبكة n200/n400؛ النص n600؛ لا تدرجات؛ الحالات الدلالية تستخدم ألوان §2.3 حصرًا.

### 2.6 الوضع الداكن (اختياري لاحقًا — الرموز محددة الآن)

> منفَّذ: البوابة (D27) والموقع العام باختيار الزائر (D28). النص على تعبئة primary/accent بـ`text-on-primary` لا `text-white`؛ و«النص القوي على الخلفية الخفيفة» (primary-700 وaccent-700) يُعاد تعريفه في الداكن.

| الرمز | فاتح | داكن |
|---|---|---|
| bg | #FFFFFF | #0C111C |
| bg-subtle | #F7F8FA | #111727 |
| surface | #FFFFFF | #151E31 |
| surface-alt | #EEF0F3 | #1A243C |
| border | #C0C3CB | #2A3349 |
| border-soft | #DCDFE5 | #1F2B47 |
| control-off (مفتاح مطفأ، دائرة اختيار فارغة، علامة «لا») | #8F95A3 (3.0:1؛ الدافئ #8F8170، 3.5:1) | #8F95A3 (4.6:1) |
| text | #1F2B47 | #F1F2F3 |
| text-muted | #576075 | #C0C3CB |
| primary (تفاعل) | #2D64A7 | #96B1D3 |
| primary-soft | #E5ECF4 | #18375B |
| accent | #B02544 | #D792A1 |
| accent-soft | #F5E4E8 | #460E1B |
| header (البوابة) | #1F2B47 نص أبيض | #0C111C |

### 2.7 قواعد الاستخدام
- نسبة الشاشة: ≥ 70% أبيض/n50، ≤ 20% primary/navy، ≤ 5% accent، الدلالية عند الحاجة فقط.
- نص على primary/accent/navy: أبيض دائمًا. نص على soft: النسخة الداكنة من نفس اللون.
- الروابط: primary-500، تحتها خط عند التحويم؛ الأزرار الأساسية primary-500 → hover 600 → active 700.
- **الإجراء الرئيسي في الموقع العام = accent (الأحمر):** «قدّم الآن» (وما يقوم مقامه في صفحة: إرسال نموذج التواصل، العودة من 404) هو الزر الممتلئ الوحيد في الـ hero، ويتكرر في الرأس والقائمة والختام. لا زر أزرق ممتلئ في الموقع العام؛ الإجراءات الثانوية («استكشف البرامج»، «تابع طلبك») روابط نصية، وحين لا يوجد تقديم مفتوح يكون الإجراء الوحيد زرًا محدّدًا بلا تعبئة. **primary للروابط والتفاعل داخل البوابة** (الأزرار الأساسية فيها primary-500 → hover 600 → active 700). قرار المالك 2026-10-23: الهوية لا تتغير، الأحمر يبقى لون «قدّم الآن»؛ يمنع هذا التعارض بين لونين لإجراء واحد.
- الهيدر: الموقع العام أبيض بشعار ملون؛ البوابة navy-500 بشعار معكوس.
- **رأس الموقع العام (2026-12-16، `components/SiteHeader.astro`):** ملتصق بالحافة العلوية ويختفي أثناء النزول (قرار المالك 2026-10-30)؛ حدّه السفلي يظهر مع الظل حين يمر المحتوى تحته فقط. على ≥ `lg`: الأقسام في **مسار مقطّع واحد** وسط الشريط (كالـ SegmentedControl في البوابة)؛ القسم الحالي مرفوع على السطح، وإبراز ينزلق إلى القسم تحت المؤشر أو التركيز. المجموعة تفتح **لوحة** بأيقونة وسطر وصف لكل صفحة من أقسام الموقع المعروفة (`lib/nav-hints.ts`؛ أي رابط آخر باسمه فقط، لا وصف مخترع)، عمودان إن زادت عن ثلاث، ولا تخرج عن الشاشة. اللغة رمز بجانب كرة (`EN`/`ع`) واسمها الكامل اسمها المقروء. الهاتف: **ورقة بطول الشاشة** صفوفها كبيرة (56px) تظهر متتابعة، الصفحة خلفها لا تتمرر، والإجراءات («قدّم الآن» · «تابع طلبك» · البوابة) مثبتة أسفلها في متناول الإبهام. كل القوائم `<details>` تعمل بلا JS. لم يُعتمد الشريط العائم على شكل كبسولة (رائج 2025–26) لأنه يتسع لأربعة روابط تقريبًا، ولأن المالك اختار الالتصاق بالحافة.
- **بلاطات الأرقام (`Kpi`) في لوحات التقارير** (المالك، 2026-12-15): أربع خلفيات تتناوب بالترتيب — `success-soft` ثم `danger-soft` ثم `warning-soft` ثم `info-soft` — والرقم بلون `*-strong` من الأسرة نفسها. **اللون هنا للتمييز البصري بين البلاطات المتجاورة فقط، لا دلالة حالة**: بلاطة حمراء لا تعني مشكلة. ما يحتاج متابعة يُقال بالكلمات (شارة «يحتاج متابعة» داخل البلاطة)، لا باللون. القائمة الهادئة (`Summary`) تبقى للوحات الأدوار، ولوحة مدير القسم بلا تغيير في أقسامها (D20). `lib/tile-contrast.test.ts` يحسب تباين الرقم والعنوان على كل خلفية في الأوضاع الثلاثة.

---

## 3. الخطوط

| الرمز | الحجم/السطر | الوزن | الاستخدام |
|---|---|---|---|
| display | 2.25rem / 1.25 | 700 | عناوين الهبوط |
| h1 | 1.875rem / 1.3 | 700 | عنوان الصفحة |
| h2 | 1.5rem / 1.35 | 700 | أقسام |
| h3 | 1.25rem / 1.4 | 600 | بطاقات، حوارات |
| h4 | 1.125rem / 1.45 | 600 | عناوين فرعية |
| body | 1rem / 1.7 | 400 | النص |
| body-strong | 1rem / 1.7 | 600 | تأكيد |
| small | 0.875rem / 1.6 | 400 | جداول، مساعدة |
| caption | 0.75rem / 1.5 | 500 | شارات، تسميات، رقاقات (Chips) فقط — **ليس** للنص الثانوي |
| mono | 0.875rem | 500 | الأرقام الجامعية، الرموز، الأرقام المرجعية (`tabular-nums`) |

الخط: **IBM Plex Sans Arabic** (400/500/600/700) مستضاف ذاتيًا؛ بديل `system-ui`. الأرقام غربية (0-9) افتراضيًا. العربية: `line-height ≥ 1.6`، لا `letter-spacing`، لا أحرف كبيرة قسرية للاتيني داخل العربية.

**قرارات الخط (بعد مقارنة Plex / Almarai / Cairo / Noto Kufi على الشاشة نفسها — لوحة «مقارنة الخطوط» في النموذج):**
1. **البوابة كلها بـ Plex** — محايد، أرقام جدولية، لاتيني من العائلة نفسها.
2. **الحد الأدنى للنص الثانوي (.s / meta / وصف تحت العنوان) = 12px (0.75rem)** لا 11px؛ عند 11px تضيق أسنان Plex على الهاتف. 11px مسموح فقط داخل الرقاقات والشارات (caption) وبوزن 600.
3. **النص الثانوي بـ `line-height 1.6`** حتى داخل صفوف القوائم.
4. **الموقع العام (Astro) فقط:** خط عرض `--font-display: "Noto Kufi Arabic"` (600/700) لعناوين Hero و H1/H2 الكبيرة (≥ 1.5rem) لإعطاء الهوية طابعًا أقوى؛ كل ما دونها Plex. لا يُستخدم Kufi في البوابة إطلاقًا ولا في النصوص الجارية. **(2026-10-26: قورن بـ Alexandria وبـ Alexandria + Montserrat للإنجليزية على لقطات حقيقية من الموقع، هاتف وسطح مكتب؛ قرار المالك: يبقى Noto Kufi.)**

---

## 4. المسافات والشبكة والاستجابة

- الوحدة 4px: `1=4, 2=8, 3=12, 4=16, 5=20, 6=24, 8=32, 10=40, 12=48, 16=64`.
- الحاويات: الموقع العام `max-w 1200px`، البوابة `max-w 1280px` + شريط جانبي 264px.
- Breakpoints: `sm 640`, `md 768`, `lg 1024`, `xl 1280`.
- الشبكة: 12 عمودًا بفجوة 24px (lg)، 4 أعمدة بفجوة 16px (sm).
- **RTL:** `dir` على `<html>`؛ Tailwind بخصائص منطقية (`ps/pe/ms/me/start/end`)؛ الأيقونات الاتجاهية (أسهم، Chevron) تُعكس بـ `rtl:-scale-x-100`؛ الشريط الجانبي في **اليمين** بالعربية واليسار بالإنجليزية.

---

## 5. الشكل والحركة والأيقونات

- الزوايا (المالك، 2026-12-15: تنعيم الشكل): `sm 6px` (شارات صغيرة)، `md 12px` (الحقول والأزرار وروابط بشكل زر وعناصر القوائم، في البوابة والموقع)، `lg 20px` (البطاقات والحوارات وحدها)، `full` (أفاتار، شرائح). كانت md 10 و lg 16. البطاقة أنعم من الحقل الذي فيها فيظهر الفرق بينهما؛ حقل بارتفاع 40px وزاوية 20px يصير بيضاويًا فيشبه شريحة لا حقلًا (لذلك نُقلت الحقول والأزرار من `rounded-lg` إلى `rounded-md`).
- الحدود: 1px n300 للحقول، n200 للفواصل؛ التركيز: حلقة 2px primary-300 خارجية. **الحد 1px للحقول والجداول (`DataTable` وكل إطار حول `<table>`) والفواصل والإطارات داخل البطاقة فقط**؛ البطاقة نفسها تُعرَّف بسطحها وظلها، لا بحدّ (المالك، 2026-12-15).
- الظلال: لون كل ظل من `--shadow-ink` (`tokens.css`): كحلي `31 43 71` في الفاتح، وبني `51 40 29` في الدافئ، وأسود في الداكن. `sm 0 1px 2px ink/.06`، `md 0 4px 12px ink/.08`، `lg 0 12px 32px ink/.12` (حوارات فقط)، و**`soft`** للبطاقات: واسع وباهت `0 1px 2px ink/.04, 0 8px 28px -6px ink/.10`.
- **`card-soft`** (أداة في `theme.css`): البطاقة = `--surface` + `shadow-soft` + `rounded-lg`، بحد 1px شفاف يُبقي مقاسها ثابتًا. يظهر الحد (`--card-edge`: `border-soft`) في الداكن، حيث لا يُرى الظل على سطح داكن، وعند `forced-colors` (التباين العالي في ويندوز يمحو الظلال). مكوّن `Card` في البوابة مبني عليها؛ لا تُضاف `border` إلى بطاقة، ولا بطاقة داخل بطاقة.
- الحركة: 150ms للحالات، 200ms للظهور، `ease-out`؛ احترام `prefers-reduced-motion`.
- تبديل الوضع (`ThemeToggle` و«المظهر» في الشريط الجانبي والإعدادات): الوضع الجديد ينكشف دائرةً تتسع من موضع الزر نفسه (View Transitions API و`clip-path: circle()`، 450ms). بلا حركة عند `prefers-reduced-motion` وفي متصفح لا يدعم الـ API: يتبدل الوضع فورًا.
- الزجاج (المالك، 2026-12-15): لِما يطفو فوق محتوى يمر تحته فقط. ثلاث أدوات في `theme.css`: `glass-bar` للأشرطة الملتصقة (السطح بنسبة `--glass-mix`: 87%، وفي الداكن 90%، وتمويه 12px)، و`glass-pop` للقوائم التي تُفتح فوق الصفحة (قائمة الاختيار على الشاشات الكبيرة) وما يطفو فوق التبويبات (4% أكثر، وتمويه 16px)؛ القائمة التي تنسدل من شريط زجاجي (البحث، المظهر، قوائم ترويسة الموقع) تبقى معتمة، لأنها داخله لا ترى إلا الشريط، و`glass-header` لبطاقة القبول الكحلية فوق صورة الصفحة الرئيسية على الشاشات الكبيرة (85% كحلي، وتمويه 20px؛ صلبة على الهاتف)، و`scrim` خلف كل حوار أو ورقة سفلية (عتمة `--scrim` لكل وضع، وتمويه 3px). النسب تُبقي `text-muted` عند 4.5:1 حتى فوق صورة سوداء أو بيضاء. تصير معتمة عند `prefers-reduced-transparency` وفي متصفح لا يدعم التمويه وفي الطباعة. **لا زجاج** على البطاقات والنماذج والجداول والأوراق نفسها والإشعارات المؤقتة والشريط الجانبي الكحلي والطباعة، ولا في شاشة أداء الاختبار (شريطها وخلفياتها معتمة: التركيز وأداء الهواتف أولًا).
- الأيقونات: **lucide-react** بحجم 20px (16 في الشارات، 24 في التنقل)، سماكة 1.75؛ كل أيقونة بلا نص تحمل `aria-label`.

---

## 6. Tokens (المرجع التنفيذي)

```css
/* packages/ui/src/tokens.css */
:root {
  --color-primary-50:#F2F5F9; --color-primary-100:#E5ECF4; --color-primary-200:#C4D3E6; --color-primary-300:#96B1D3;
  --color-primary-400:#618ABD; --color-primary-500:#2D64A7; --color-primary-600:#26558D; --color-primary-700:#1F4674;
  --color-primary-800:#18375B; --color-primary-900:#122842;
  --color-accent-50:#FAF1F3;  --color-accent-100:#F5E4E8;  --color-accent-200:#E8C1CA;  --color-accent-300:#D792A1;
  --color-accent-400:#C35B72; --color-accent-500:#B02544; --color-accent-600:#951F39; --color-accent-700:#7B192F;
  --color-accent-800:#601425; --color-accent-900:#460E1B;
  --color-navy-50:#F1F2F3; --color-navy-100:#E4E5E8; --color-navy-200:#C0C3CB; --color-navy-300:#8F95A3; --color-navy-400:#576075;
  --color-navy-500:#1F2B47; --color-navy-600:#1A243C; --color-navy-700:#151E31; --color-navy-800:#111727; --color-navy-900:#0C111C;
  --color-n0:#FFFFFF; --color-n50:#F7F8FA; --color-n100:#EEF0F3; --color-n200:#DCDFE5; --color-n300:#C0C3CB; --color-n400:#8F95A3;
  --color-n500:#576075; --color-n600:#3B4459; --color-n800:#1F2B47; --color-n900:#111318;
  --color-success:#1E7F4F; --color-success-soft:#E6F4EC; --color-success-strong:#14603A;
  --color-warning:#B7791F; --color-warning-soft:#FBF3E3; --color-warning-strong:#8A5A14;
  --color-danger:#C0392B;  --color-danger-soft:#FBE9E7;  --color-danger-strong:#922B20;
  --color-info:#2D64A7;    --color-info-soft:#E5ECF4;    --color-info-strong:#1F4674;
  /* semantic */
  --bg:var(--color-n0); --bg-subtle:var(--color-n50); --surface:var(--color-n0); --surface-alt:var(--color-n100);
  --border:var(--color-n300); --border-soft:var(--color-n200); --control-off:var(--color-n400); /* الدافئ #8F8170 */ --text:var(--color-n800); --text-muted:var(--color-n500);
  --text-inverse:#FFFFFF; --primary:var(--color-primary-500); --primary-hover:var(--color-primary-600); --primary-soft:var(--color-primary-100);
  --accent:var(--color-accent-500); --accent-hover:var(--color-accent-600); --accent-soft:var(--color-accent-100);
  --header-bg:var(--color-navy-500); --focus-ring:var(--color-primary-300);
  --radius-sm:6px; --radius-md:12px; --radius-lg:20px; --radius-full:9999px;
  --shadow-ink:31 43 71; /* الدافئ 51 40 29، الداكن 0 0 0 */
  --shadow-sm:0 1px 2px rgb(var(--shadow-ink)/.06); --shadow-md:0 4px 12px rgb(var(--shadow-ink)/.08); --shadow-lg:0 12px 32px rgb(var(--shadow-ink)/.12);
  --shadow-soft:0 1px 2px rgb(var(--shadow-ink)/.04),0 8px 28px -6px rgb(var(--shadow-ink)/.10);
  --font-sans:"IBM Plex Sans Arabic",system-ui,sans-serif; --font-mono:"IBM Plex Mono",ui-monospace,monospace;
  --font-display:"Noto Kufi Arabic",var(--font-sans); /* الموقع العام فقط — عناوين ≥ 1.5rem */
  /* الحركة في packages/ui/src/motion.css: --ease-out:cubic-bezier(.2,.8,.2,1); --dur-1…4: 150/250/400/700ms */
}
:root[data-theme="dark"] { /* §2.6 */ }
```
Tailwind 4: `@theme { --color-primary: var(--primary); ... }` فتُستخدم `bg-primary text-text border-border`.

---

## 7. المكوّنات

### 7.1 الفهرس

| المكوّن | المتغيرات | الحالات | ملاحظات وصولية |
|---|---|---|---|
| Button | primary, secondary (primary-soft), outline, ghost, danger, link؛ sm/md/lg؛ icon-start/end | default, hover, active, focus, disabled, loading | نص دائمًا (أو `aria-label` لأيقونة فقط)؛ loading يعطّل ويُظهر Spinner |
| IconButton | نفس الأعلى | – | `aria-label` إلزامي، tooltip |
| Input / Textarea | md/lg؛ prefix/suffix؛ عدّاد أحرف | default, focus, error, disabled, readonly | يرتبط بـ `FormField` |
| Select / Combobox | مفرد، بحث للقوائم ≥ 9 خيارات (يتجاهل اختلاف الإملاء العربي)، مجموعات، سطر ثانٍ وشارة لكل خيار | – | `components/Select.tsx` (المالك، 2026-11-07: على مستوى النظام): `Select` بديل مباشر لـ `<select>` (نفس `<option>/<optgroup>` و`value`/`onChange(e)`/`name`/`required`)، و`ChoiceField` صفًّا في بطاقة النموذج؛ Sheet من الأسفل على < `lg` وقائمة ملتصقة بالزر على ≥ `lg`؛ `role=combobox` + `listbox` + `aria-activedescendant`، الأسهم وEnter وEsc وحرف للقفز. لا `<select>` أصلي في البوابة؛ الموقع العام يُبقيه أصليًا بمظهر موحَّد. |
| DatePicker / DateTimePicker | تاريخ، تاريخ+وقت، مدى | – | كتابة يدوية + تقويم؛ تقويم ميلادي |
| PhoneInput | رمز الدولة (افتراضي SD +249) | error | تطبيع E.164 على الخادم |
| OTPInput | 6 خانات | error, resend-countdown | لصق كامل مدعوم |
| PasswordInput | إظهار/إخفاء، مؤشر قوة | – | – |
| Checkbox / Radio / Switch | مع وصف | indeterminate | – |
| FormField | label, hint, error, required, optional | – | `aria-describedby`, `aria-invalid` |
| FileDropzone | مفرد/متعدد، أنواع/حجم، تقدم، معاينة | uploading, error, done | زر بديل للسحب؛ رسائل خطأ محددة |
| Card | flat, outlined, elevated؛ header/footer | clickable | – |
| StatCard (KPI) | قيمة، عنوان، فرق، أيقونة، رابط | loading | – |
| Table | كثيف/عادي؛ فرز؛ اختيار؛ ثابت الرأس؛ أعمدة مثبّتة؛ صف قابل للتوسيع؛ إجراءات | loading (skeleton), empty, error | `<table>` حقيقي؛ على `sm` تتحول إلى `CardList` تلقائيًا |
| Pagination | أرقام + حجم صفحة؛ cursor (تحميل المزيد) | – | – |
| FilterBar | بحث + فلاتر (Select/Date/Chips) + إعادة تعيين + عدد النتائج | – | الحالة في URL |
| Tabs | خط سفلي / حبوب | – | Radix Tabs |
| StatusBadge | حسب §2.4 | – | نص + لون (لا لون فقط) |
| Tag / Chip | قابل للإزالة | – | – |
| Avatar / AvatarGroup | صورة/أحرف | – | – |
| Breadcrumb | – | – | `nav aria-label` |
| PageHeader | عنوان، وصف، Breadcrumb، إجراءات، تبويبات | – | – |
| Sidebar / NavItem / NavGroup | مطوي/ممتد؛ شارة عدد | active | `aria-current` |
| TopBar | شعار، بحث، جرس، لغة، قائمة المستخدم | – | – |
| BottomNav (موبايل) | 4–5 عناصر | active | للطالب والأستاذ |
| Drawer | start/end؛ أحجام | – | Focus trap, Esc |
| Dialog / ConfirmDialog | sm/md/lg؛ خطر | loading | Focus trap؛ الحذف يتطلب كتابة اسم العنصر عند الأثر الكبير |
| Toast | success/info/warning/danger؛ إجراء | – | `aria-live=polite` |
| Alert / Banner | نفس الألوان؛ قابل للإغلاق | – | – |
| EmptyState | أيقونة، عنوان، وصف، إجراء | – | – |
| Skeleton / Spinner / ProgressBar | – | – | `aria-busy` |
| Stepper (Wizard) | أفقي/عمودي؛ خطوات مكتملة/حالية/قادمة | error | يُستخدم للتقديم والتسجيل وإنشاء الاختبار |
| Timeline | تاريخ الحالات (من، إلى، بواسطة، ملاحظة) | – | – |
| Tooltip / Popover / DropdownMenu | – | – | Radix |
| NotificationBell / NotificationItem | غير مقروء، فئة، إجراء | – | – |
| Countdown | للاختبار (من `deadline_at` وserver time) | warning < 5 دقائق | يعلن بقاء الوقت بـ `aria-live` عند 5/1 دقيقة |
| RichTextEditor | عناوين، قوائم، روابط، صور (من الوسائط)، جداول بسيطة | – | يُطهَّر في الخادم |
| MarkdownViewer / BlockRenderer | كتل الصفحات | – | – |
| VideoPlayer | Bunny embed (إنتاج) / `<video>` (تطوير) | – | تعليقات لاحقًا |
| Logo | full, horizontal, mark, mono, inverse | – | – |
| LanguageSwitch / ThemeToggle | – | – | – |
| DataExportButton | CSV/PDF | loading | – |
| StatusTransitionMenu | يعرض `allowed_transitions` من الـ API | – | يطلب ملاحظة عند الرفض/الإرجاع |

### 7.1b مكوّنات الهاتف (ملمس iOS — المواصفة الكاملة في `09-mobile-experience.md` §5)
TabBar (ملتصق بالحافة السفلية، شارات)، NavigationBar (عنوان كبير → مضمَّن)، Sheet (Detents نصف/كامل، مقبض)، ActionSheet، SegmentedControl، GroupedList/ListRow، SwipeActions، PullToRefresh، CapsuleToast، CardCourse، CountdownPill، OfflineBanner، DownloadButton، InstallPrompt، SearchBar. القاعدة: على الشاشات < `lg` تُستبدل Dialog بـ Sheet، وDropdownMenu بـ ActionSheet، وTable بـ GroupedList، وToast بـ CapsuleToast تلقائيًا عبر نفس الـ API.

### 7.2 تشريح المكوّنات المركّبة
- **Table:** `Toolbar (FilterBar + Actions)` → `Table` → `Footer (Pagination + selection summary)`. الأعمدة تُعرَّف بمصفوفة `{key, header, cell, sortable, width, hideOnMobile}`؛ الصفوف الطويلة على الموبايل تُعرض بطاقة بـ 3 حقول أولية + "المزيد".
- **Form:** `FormLayout` (عمود/عمودان) من `FormField`s؛ التحقق على `blur` ثم عند الإرسال؛ الأخطاء من الخادم تُربط بحقولها (`errors.field`) والباقي في `Alert` أعلى النموذج؛ زر الإرسال يعطَّل أثناء الإرسال فقط.
- **Wizard:** خطوات مستقلة الحفظ (مسودة على الخادم بعد كل خطوة)، شريط تقدم، ملخص قبل الإرسال.
- **Dialog للحذف:** عنوان بصيغة "حذف X؟"، وصف الأثر، زر خطر، إلغاء أولًا في ترتيب التركيز.
- **Notification:** أيقونة الفئة، عنوان، نص مختصر، زمن نسبي، نقطة غير مقروء، إجراء واحد.

---

## 8. الأنماط

| النمط | القاعدة |
|---|---|
| القوائم الكبيرة | ترقيم خادم دائمًا؛ فلاتر في URL؛ حفظ آخر فلتر لكل صفحة في `localStorage` |
| الحالات الفارغة | لكل قائمة `EmptyState` بإجراء أساسي واحد (مثلًا "أضف مادة") |
| التحميل | Skeleton بنفس شكل المحتوى (لا Spinner مركزي للصفحات) |
| الأخطاء | Alert داخل السياق + زر إعادة المحاولة؛ أخطاء 403 تشرح النطاق؛ 404 صفحة موحدة |
| الإجراءات المدمّرة | Confirm دائمًا؛ الأثر الكبير يتطلب كتابة الاسم؛ Toast مع "تراجع" حيث يمكن |
| الحفظ | حفظ صريح (زر) في النماذج؛ حفظ تلقائي فقط في الاختبار والمسودات مع مؤشر "تم الحفظ HH:MM" |
| الرفع | شريط تقدم، إلغاء، إعادة محاولة؛ الفيديو مباشر إلى Bunny (إنتاج) |
| الحالة والتاريخ | كل كيان بحالة يعرض `StatusBadge` + تبويب "السجل" بـ Timeline |
| الأرقام والتواريخ | أرقام غربية؛ التاريخ `d MMM yyyy` بالعربية؛ الوقت 12 ساعة بـ ص/م؛ النسبي ("قبل 3 دقائق") في القوائم فقط |
| ثنائية اللغة | حقول `AR` إلزامية و`EN` اختيارية بتبويب لغة في النموذج |
| الطباعة/PDF | قالب واحد بترويسة الشعار الأفقي واسم الكلية ورقم مرجعي وQR |
| الإشعارات | الجرس في TopBar؛ لوحة منسدلة بآخر 10؛ صفحة كاملة بفلاتر |
| البحث | حقل واحد في TopBar (البوابة) يبحث في نطاق المستخدم (طلاب، مواد، طلبات) |

---

## 9. الهياكل (Shells)

| الهيكل | المكوّنات | ملاحظات |
|---|---|---|
| **الموقع العام** | Header (شعار أفقي، قائمة، لغة، زر "قدّم الآن" accent) → المحتوى → Footer (اتصال، روابط، سياسات، اجتماعي، شعار معكوس على navy) | عرض 1200px؛ أقسام بتناوب أبيض/n50 |
| **البوابة — سطح المكتب (≥ lg)** | TopBar (navy) + Sidebar (يمين، 264px، مطوي 72px) + المحتوى (`PageHeader` + جسم) | الإدارة والأساتذة على الحاسوب |
| **البوابة — الهاتف (< lg)** | **هاتف-أولًا للطالب والأستاذ:** NavigationBar بعنوان كبير + محتوى + TabBar ملتصق بالأسفل (5 تبويبات)؛ الأدوار الإدارية: Drawer + TabBar بثلاثة تبويبات (الرئيسية/الإشعارات/أنا) | الوضع الداكن مدعوم من المرحلة الأولى؛ التفاصيل في 09 |
| **المصادقة** | بطاقة مركزية 440px على n50 بشعار كامل | تسجيل الدخول، التسجيل (Wizard)، استعادة، تفعيل |
| **الزائر (متابعة الطلب)** | داخل الموقع العام بجلسة OTP؛ بطاقة واسعة 800px | لا شريط جانبي |
| **الاختبار** | شاشة مركّزة: عداد ثابت أعلى، سؤال، تنقل أسئلة جانبي، بلا Sidebar | منع الخروج العرضي بتأكيد |
| **الطباعة** | A4، ترويسة، جدول، تذييل برقم الصفحة | WeasyPrint |

---

### 9.1 قرارات معتمدة بعد التنفيذ (مراجعة 2026-10-04، UX12)

هذه اختلافات بين ما سبق في هذه الوثيقة وما بُني فعلًا. اعتُمدت لتوصف بدل أن تُعدّ أخطاء:
- **رأس صفحات الموقع (`PageHead feature`):** تدرّج كحلي هادئ مع زخرفة خطية خفيفة في صفحات «عن الكلية» والقبول والقسم والبرنامج. استثناء محدود من «لا تدرجات» (§1 و§2). يبقى ممنوعًا في البوابة والرسوم البيانية والأزرار.
- **المصادقة على الشاشات الكبيرة:** شاشة مقسومة، فيها النموذج بجانب لوحة كحلية تشرح ما في البوابة، بدل البطاقة المركزية 440px في §9. على الهاتف تبقى صفحة واحدة بالترتيب نفسه.
- **عناوين الموقع:** Kufi للعناوين من 1.5rem فما فوق فقط. عناوين الأقسام 1.5rem، وعناوين البطاقات والأرقام بـ Plex. وزن 700 من Plex محمّل في الموقع حتى لا يُصطنع.
- **الحد الأدنى 12px للنص الثانوي:** الجمل والمساعدة والتسميات الطويلة بـ `text-xs`. يبقى 11px لما هو قصير بطبيعته: الشارات، وأسماء المحاور، وبلاطات التاريخ، والتسمية القصيرة تحت رقم.
- **لون التركيز:** `--focus-ring` هو `primary` في الفاتح (6:1) والأزرق الفاتح في الداكن. لا يُستعمل `primary-300` على أسطح فاتحة (2.2:1).

## 10. قائمة الوصولية (تُفحص في المراجعة)

تباين AA، ترتيب تركيز منطقي، حلقة تركيز مرئية، `aria-label` للأيقونات، `aria-live` للتحديثات، Focus trap في الحوارات، Esc للإغلاق، أهداف لمس ≥ 44px، لا معلومات باللون وحده، نص بديل للصور، `lang`/`dir` صحيحان، دعم تكبير 200%، `prefers-reduced-motion`.

---

## 11. التنفيذ في `packages/ui`

> **الوضع الفعلي (مراجعة 2026-12-16):** `packages/ui` يحوي CSS فقط: `src/theme.css` و`src/tokens.css`
> و`src/motion.css`. مكوّنات React في البوابة نفسها، `apps/portal/src/components/` (أهمها `ui.tsx`
> و`dashboard.tsx` و`DataTable.tsx` و`Select.tsx`)، ومكوّنات الموقع العام في `apps/landing/src/components/`.
> الخطة أدناه هي التصميم الأول؛ ملخّص الموجود فعلًا في `docs/review/DESIGN_SYSTEM.md`.

```
packages/ui/
  src/tokens.css            §6
  src/theme.css             Tailwind @theme + base (fonts, reset, rtl utilities)
  src/fonts/                IBM Plex Sans Arabic woff2
  src/components/<Name>/    Name.tsx, Name.test.tsx, index.ts
  src/patterns/             DataTable, FormLayout, Wizard, StatusTimeline, PageShell, AuthShell, PublicShell
  src/icons.ts              إعادة تصدير lucide المستخدمة فقط
  src/index.ts
  styleguide/               صفحة عرض داخل البوابة `/dev/styleguide` (بلا Storybook في البداية)
```
قواعد: كل مكوّن يقبل `className` ويُمرّر `ref`؛ لا ألوان صريحة؛ اختبارات وصولية بـ `vitest-axe` للمكوّنات التفاعلية.
