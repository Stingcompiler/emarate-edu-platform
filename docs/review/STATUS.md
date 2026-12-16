# حالة المراجعة الآلية — review/auto-2026-12-16

ملف للاستئناف: إن انقطع التشغيل فابدأ من أول مرحلة غير مكتملة.

| المرحلة | الحالة |
|---|---|
| 1. الفهم (الخريطة، خط الأساس، BUSINESS_LOGIC.md) | مكتملة |
| 2. المراجعة بالمستويات (REVIEW_REPORT.md، SYSTEM_DESIGN.md، DESIGN_SYSTEM.md) | مكتملة (57 ملاحظة) |
| 3. الإصلاح | مكتملة: 31 إصلاحًا، لا شيء أُعيد (انظر «سجل الإصلاح» أدناه) |
| 4. تقرير الإصلاح (FIX_REPORT.md) | مكتملة |
| 5. التسليم (دفع، وسم، دمج، نشر، فحص صحة) | جارٍ |

## خط الأساس (main عند `aefa320`، 2026-12-16)

| الفحص | الأمر | النتيجة |
|---|---|---|
| Backend lint | `cd backend && uv run ruff check .` | نجح (0 مشكلة) |
| Backend format | `uv run ruff format --check .` | نجح |
| Backend tests (SQLite) | `uv run pytest` | 3732 نجح، 6 تخطٍّ (تحتاج PostgreSQL) |
| Backend tests (PostgreSQL) | في CI فقط | خادم PostgreSQL المحلي على 5432 ليس لهذا المشروع، فلم يُستخدم |
| Migrations complete | `manage.py makemigrations --check` | لا تغييرات |
| OpenAPI | `manage.py spectacular --fail-on-warn --validate` | نجح |
| Frontend typecheck | `pnpm typecheck` | نجح |
| Frontend tests | `pnpm test` | 216 نجح |
| Build (portal + landing + packages) | `pnpm build` | نجح |
| UI lint | `bash scripts/lint-ui.sh` | نجح |
| Prettier (الملفات المتتبَّعة) | `prettier --check` | نجح (الملفات غير المتتبَّعة مثل `Claude outputs/` خارج النطاق) |
| `check --deploy` بإعدادات الإنتاج | — | لم يُشغَّل محليًا: إعدادات الإنتاج تتطلب متغيرات بيئة حقيقية (Redis، Bunny…) |

## افتراضات اتُّخذت دون سؤال المالك

- الملفات غير المتتبَّعة (`Claude outputs/`، `.scratch/`، `.opencode/`، `opencode.json`) مخرجات أدوات محلية وليست جزءًا من المشروع؛ بعضها وسائط كبيرة. لم تُلتزم في الفرع (لن تضيع: لا شيء في المراجعة يحذفها).
- قواعد `CLAUDE.md` تبقى سارية: كل تغيير يمر عبر طلب دمج (PR) ويُدمج بعد نجاح CI، ولا دفع قسري.

## سجل الإصلاح (يُحدَّث بعد كل التزام)

| المعرّف | الحالة | الالتزام |
|---|---|---|
| L1-001 | مُصلح | `git log --grep "L1-001"` |
| L1-002 | مُصلح | `git log --grep "L1-002"` |
| L1-003 | مُصلح | `git log --grep "L1-003"` |
| L1-004 | مُصلح | `git log --grep "L1-004"` |
| L1-005 | مُصلح | `git log --grep "L1-005"` |
| L1-006 | مُصلح | `git log --grep "L1-006"` |
| L1-007 | مُصلح | `git log --grep "L1-007"` |
| L1-008 | مُصلح | `git log --grep "L1-008"` |
| L2-002 | مُصلح | `git log --grep "L2-002"` |
| L2-004 | مُصلح | `git log --grep "L2-004"` |
| L2-011 | مُصلح | `git log --grep "L2-011"` |
| L3-001 | مُصلح | `git log --grep "L3-001"` |
| L3-002 | مُصلح | `git log --grep "L3-002"` |
| L3-006 | مُصلح | `git log --grep "L3-006"` |
| L4-001 | مُصلح | `git log --grep "L4-001"` |
| L4-003 | مُصلح | `git log --grep "L4-003"` |
| L4-004 | مُصلح | `git log --grep "L4-004"` |
| L4-007 | مُصلح | `git log --grep "L4-007"` |
| L4-008 | مُصلح | `git log --grep "L4-008"` |
| L4-011 | مُصلح | `git log --grep "L4-011"` |
| L4-012 | مُصلح | `git log --grep "L4-012"` |
| L5-001 | مُصلح | `git log --grep "L5-001"` |
| L5-002 | مُصلح | `git log --grep "L5-002"` |
| L5-004 | مُصلح | `git log --grep "L5-004"` |
| L5-005 | مُصلح | `git log --grep "L5-005"` |
| L6-001 | مُصلح | `git log --grep "L6-001"` |
| L6-002 | مُصلح | `git log --grep "L6-002"` |
| L6-004 | مُصلح | `git log --grep "L6-004"` |
| L6-005 | مُصلح | `git log --grep "L6-005"` |
| L6-006 | مُصلح | `git log --grep "L6-006"` |
| L6-007 | مُصلح | `git log --grep "L6-007"` |
