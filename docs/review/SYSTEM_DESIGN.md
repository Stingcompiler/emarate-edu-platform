# تصميم النظام كما هو الآن — SYSTEM_DESIGN.md

> يصف هذا المستند النظام كما وُجد في الكود يوم 2026-12-16 (لا كما خُطِّط له في `docs/05-system-design.md`)،
> ثم يسرد نقاط الضعف. التفاصيل الكاملة لكل نقطة ضعف مع الإصلاح في `REVIEW_REPORT.md` (المستوى 2).

## 1. المكوّنات

- **البوابة** `apps/portal`: تطبيق React 19 (SPA) مع react-router وTanStack Query، يتصل بالخادم عبر `@ecst/api` (عميل مولَّد من OpenAPI)، وهو PWA فيه Service Worker وإشعارات Push.
- **الموقع العام** `apps/landing`: Astro ثابت، يُبنى من `/api/public/*` بمفتاح `X-Site-Build`، ويُعاد بناؤه عند نشر محتوى.
- **الخادم** `backend/`: خدمة Django 6.1 + DRF واحدة خلف Caddy وgunicorn، بثلاثة جذور:
  - `/api/v1`: يتطلب الدخول (JWT في كوكيز HttpOnly + CSRF).
  - `/api/public`: مجهول الهوية ومخزَّن مؤقتًا.
  - `/api/visitor`: جلسة زائر بـ OTP.
- **المهام الخلفية:** عامل Celery مع beat بداخله (18 مهمة؛ الجدول في `config/settings/base.py`).
- **البيانات:** PostgreSQL في الإنتاج (SQLite في التطوير). Redis للتخزين المؤقت والحدّ من الطلبات (throttles) والأقفال ووسيط Celery. الملفات على Bunny Storage (منطقة خاصة بروابط موقّعة، ومنطقة عامة).
- **خدمات خارجية:** البريد (Brevo/Resend/SMTP)، Web Push (VAPID)، نسخ احتياطية خارج الخادم على Cloudflare R2، Sentry (اختياري).
- **التشغيل:** كله على خادم VPS واحد عبر systemd: `ecst-api`، `ecst-worker`، `ecst-site-build`، `ecst-backup.timer`، `ecst-autodeploy.timer` (كل دقيقتين: ينتظر نجاح CI ثم يشغّل `scripts/vps/release.sh`).

```mermaid
flowchart LR
  subgraph Clients
    P["Portal SPA (React 19, TanStack Query, PWA)"]
    L["Public site (Astro static)"]
  end
  subgraph VPS["VPS /opt/ecst - systemd"]
    C["Caddy (TLS, static files)"]
    A["ecst-api: gunicorn + Django/DRF<br/>/api/v1 · /api/public · /api/visitor"]
    W["ecst-worker: Celery worker + embedded beat"]
    SB["ecst-site-build (astro build)"]
    BK["ecst-backup.timer (core.backups)"]
    AD["ecst-autodeploy.timer → release.sh"]
    PG[("PostgreSQL")]
    R[("Redis: cache, throttles, locks, broker")]
    D[("Local disk: backups, upload temp")]
  end
  GH["GitHub Actions CI"]
  BU["Bunny Storage / Stream"]
  EM["Brevo / Resend / SMTP"]
  WP["Web Push services"]
  R2["Cloudflare R2 (offsite backups)"]
  P --> C
  L --> C
  C -->|"/api"| A
  C -->|"static files"| SB
  A --> PG
  A --> R
  A -->|"signed links"| BU
  W --> PG
  W --> R
  W --> EM
  W --> WP
  W --> BU
  W -->|"rebuild hook"| SB
  SB -->|"/api/public + X-Site-Build"| A
  BK --> PG
  BK --> D
  W -->|"sync every 6h"| R2
  AD -->|"poll checks"| GH
```

## 2. تطبيقات Django ومسؤولياتها

| التطبيق | يملك |
|---|---|
| `core` | النماذج الأساسية، صيغة الأخطاء الموحّدة (RFC 9457)، الترقيم (pagination)، منع التكرار (idempotency)، الوسائط (معاملة لكل طلب كتابة، وضع الصيانة)، النسخ الاحتياطي والاستعادة، الحذف الجماعي، فحص الصحة |
| `accounts` | المستخدم، تعيينات الأدوار، `rbac.py` (الصلاحيات)، JWT في الكوكيز، OTP، تسجيل الطالب الذاتي، روابط التفعيل |
| `organization` | الكلية ← القسم ← البرنامج، إعدادات النظام، الكتالوج العام |
| `academic` | الأعوام والفصول، المواد، تقديمات المواد، الأساتذة، عضوية الأقسام، القيد في المواد |
| `students` | سجل الطالب، الاستيراد، تسلسل الرقم الجامعي، الترفيع |
| `learning` | المحاضرات ومرفقاتها، الواجبات، التسليمات بنسخها ودرجاتها |
| `exams` | الاختبارات، الأسئلة، المحاولات، الإجابات، التصحيح الآلي |
| `results` | سلّم الدرجات، دفعات الاستيراد، النتيجة الأكاديمية، التصحيحات، إظهار الفصل |
| `student_affairs` | اللوائح، حالات الطلاب، بلاغات المخالفات |
| `notifications` | الإشعار، المستلمون، اشتراكات Push، التفضيلات، صندوق البريد الصادر (Outbox)، تنبيهات الموارد البشرية |
| `admissions` | دورات القبول، فرص البرامج، القوالب، الطلبات ومستنداتها وتاريخها |
| `contacts`، `inquiries` | الزائر وجلسته، الاستفسارات |
| `content` | محتوى الموقع، دليل الكوادر، طلبات الحذف |
| `live`، `files`، `reports`، `audit` | البث، الملفات وسلة المحذوفات، التقارير، سجل التدقيق |

## 3. نموذج البيانات (الكيانات الأساسية)

```mermaid
erDiagram
  College ||--o{ Department : has
  Department ||--o{ Program : has
  Program ||--o{ Course : offers
  AcademicYear ||--o{ Term : has
  Course ||--o{ CourseOffering : runs
  Term ||--o{ CourseOffering : in
  CourseOffering ||--o{ OfferingInstructor : taught_by
  User ||--o{ OfferingInstructor : teaches
  User ||--o{ RoleAssignment : holds
  Department |o--o{ RoleAssignment : scopes
  User |o--o| StudentRecord : owns
  Program ||--o{ StudentRecord : enrolls
  StudentRecord ||--o{ Enrollment : has
  CourseOffering ||--o{ Enrollment : has
  CourseOffering ||--o{ Lecture : has
  CourseOffering ||--o{ Assignment : has
  Assignment ||--o{ Submission : receives
  StudentRecord ||--o{ Submission : makes
  CourseOffering ||--o{ Exam : has
  Exam ||--o{ Question : has
  Exam ||--o{ ExamAttempt : has
  StudentRecord ||--o{ ExamAttempt : takes
  ExamAttempt ||--o{ StudentAnswer : has
  Question ||--o{ StudentAnswer : answered_in
  ResultImportBatch ||--o{ AcademicResult : creates
  StudentRecord ||--o{ AcademicResult : gets
  CourseOffering ||--o{ AcademicResult : for
  AdmissionCycle ||--o{ ProgramIntake : opens
  Program ||--o{ ProgramIntake : has
  ProgramIntake ||--o{ Application : receives
  Contact ||--o{ Application : submits
  Application |o--o| StudentRecord : becomes
  Notification ||--o{ NotificationRecipient : fans_out
  User ||--o{ NotificationRecipient : receives
  User |o--o{ AuditLog : acts
```

## 4. المسارات الرئيسية

- **الدخول:** `POST /api/v1/auth/login` يضع كوكيز `access` (15 دقيقة) و`refresh` (7 أيام، يُدوَّر ويُبطَل القديم). كل طلب كتابة يحتاج `X-CSRFToken`. عشر محاولات فاشلة تقفل الحساب 15 دقيقة.
- **تفعيل الطالب:** الرقم الجامعي + الاسم + البرنامج ← رمز OTP بالبريد ← كلمة المرور. قد يصير طلب موافقة إن اختلف البريد عن الرسمي.
- **القبول:** الزائر (OTP) ← مسودة طلب ← تقديم ← مراجعة المسجل وقراره ← تسجيل المقبول (ينشأ سجل طالب برقم جامعي) ← تفعيل الحساب.
- **التدريس:** تقديم المادة ← محاضرات وواجبات واختبارات ← نتائج الفصل باستيراد Excel ← اعتماد ← نشر ← إشعار.
- **الإشعارات:** `notify()` يكتب الإشعار، وبعد إتمام المعاملة يُرسل `fan_out` إلى الطابور، فينشئ المستلمين ورسائل البريد (Outbox بإعادة محاولة) وإشعارات Push.
- **النشر:** دمج في `main` ← CI ← `autodeploy.sh` ينتظر الوظائف الأربع المطلوبة ← يبني ← `release.sh` (ترحيلات، إعادة تشغيل، فحص صحة، رجوع للكود السابق عند الفشل).
- **النسخ الاحتياطي:** يوميًا وعند الطلب من البوابة، `pg_dump` مشفّر، 8 نسخ محلية، ومزامنة إلى R2 كل 6 ساعات (30 نسخة).

```mermaid
sequenceDiagram
  autonumber
  participant S as Student portal
  participant API as Django API
  participant DB as PostgreSQL
  participant B as Celery beat
  participant W as Celery worker
  participant T as Teacher or Registrar
  S->>API: POST exams/ID/attempts
  API->>DB: check window, enrollment, attempts left
  API->>DB: INSERT ExamAttempt with deadline_at and AuditLog
  API-->>S: attempt and deadline_at
  loop every answer
    S->>API: PUT attempts/ID/answers/QID
    API->>DB: lock attempt, check deadline plus grace, upsert StudentAnswer
  end
  alt student submits
    S->>API: POST attempts/ID/submit
    API->>DB: lock attempt, SUBMITTED, auto-grade, AuditLog
    API-->>S: attempt, score only if result_visible
  else deadline passes
    B->>W: close_expired_attempts every 60 s
    W->>DB: lock each overdue attempt, AUTO_SUBMITTED, grade
    W->>DB: exams past closes_at plus 5 min become CLOSED
  end
  T->>API: results batch commit then publish
  API->>DB: AcademicResult is_published, Notification row
  API->>W: on_commit fan_out.delay via Redis
  W->>DB: NotificationRecipient and Outbox rows
  W-->>S: web push per subscription
  B->>W: deliver_outbox every 5 min sends emails
```

## 5. نقاط الضعف (ملخص؛ التفاصيل في REVIEW_REPORT.md)

| المعرّف | نقطة الضعف | القرار |
|---|---|---|
| L2-001 | Redis نقطة اعتماد واحدة: إن توقف تعطّل الحدّ من الطلبات فتسقط الواجهة كلها، وإرسال المهمة بعد حفظ الكتابة يرمي خطأ 500 رغم أن الكتابة حُفظت | إصلاح جزئي (الإرسال إلى الطابور) + قرار (فتح الحدّ عند تعطّل Redis) |
| L2-002 | إشعار ضاع إرسال توزيعه لا يُستعاد أبدًا | إصلاح |
| L2-003 | طابور واحد بلا حدود زمنية للمهام: نسخة احتياطية أو رفع كبير قد يؤخر إغلاق الاختبارات | قرار (عامل ثانٍ) |
| L2-004 | إغلاق الاختبارات المنتهية يقرأ كل المحاولات الجارية ويصفّيها في Python، ويحفظ كل إجابة على حدة | إصلاح |
| L2-005 | النشر يشغّل الترحيلات دون نسخة احتياطية قبلها، والرجوع يعيد الكود فقط | اقتراح (يمس خادم الإنتاج) |
| L2-006 | النشر الآلي يشغّل `release.sh` القادم من المستودع بصلاحية root | قرار |
| L2-007 | `core` يستورد تطبيقات المجال، وأسماء خاصة (`_PublicRead`، `_hash_national_id`) تُستورد بين التطبيقات | اقتراح (إعادة هيكلة) |
| L2-008 | نحو 21 نقطة تُرجع قوائم بلا ترقيم، وبعضها يقصّ بصمت | اقتراح (يغيّر عقد API) |
| L2-009 | جدول منع التكرار يكبر بلا حد | إصلاح |
| L2-010 | السجلات بلا معرّف طلب، فلا يمكن ربط سطور الطلب الواحد | اقتراح |
| L2-011 | خطوات قد تُنفَّذ مرتين (تذكير الاختبار، نشر دفعة النتائج) | إصلاح |
| L2-012 | التقارير تُحسب كاملة عند كل طلب | اقتراح |
