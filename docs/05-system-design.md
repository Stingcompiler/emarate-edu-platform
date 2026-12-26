# تصميم النظام — System Design

> إصدار 1.0 — 2026-09-27. مرجع البناء التقني. يعتمد على `02-build-plan.md` (القرارات D1–D21) و`03-roles-and-permissions.md` v2.1 (الأدوار). عند التعارض: الأدوار ← 03، القرارات ← 02، التقنية ← هذا المستند.

---

## 1. الهدف والمبادئ

المنصة = **موقع عام** (تعريف، برامج، قبول، تواصل) + **بوابة أكاديمية** (طلاب، أساتذة، إدارة) على **Backend واحد**.

| المبدأ | التطبيق |
|---|---|
| الخادم هو المرجع | كل صلاحية، كل حالة، كل زمن (اختبار/مواعيد) يُحسم في الخادم؛ الواجهة تعرض فقط. |
| كيان واحد لكل مفهوم | هوية الطالب = `StudentRecord` وحدها؛ المستخدم `User` للدخول فقط؛ الزائر `Contact` بلا حساب. |
| البُعد الزمني صريح | كل نشاط أكاديمي يرتبط بـ `Term` عبر `CourseOffering`؛ لا "سنة" بمعنى مزدوج. |
| الحالات آلات صريحة | جدول انتقالات واحد لكل كيان + تاريخ append-only + صلاحية لكل انتقال. |
| كل عملية حساسة مسجَّلة | `AuditLog` بقيم قبل/بعد من طبقة Services. |
| ما يزيد عن ثانية يذهب للخلفية | Celery (Eager في التطوير). |
| توافق SQLite/Postgres | التطوير على SQLite، الإنتاج على Postgres؛ الكود يلتزم بالمشترك (§4). |
| الملفات خاصة افتراضيًا | لا رابط مباشر لملف طالب أو محاضرة؛ روابط موقّعة قصيرة العمر. |

---

## 2. السياق

```
الزائر ──▶ الموقع العام (Astro ثابت) ──▶ /api/public  ┐
الطالب/الأستاذ/الإدارة ──▶ البوابة (React PWA) ──▶ /api/v1 ┼──▶ Django API ──▶ DB (SQLite dev / Postgres prod)
                                                        │              ├──▶ Celery (Eager dev / Redis prod)
                                                        │              ├──▶ الملفات (media/ dev / Bunny prod)
                                                        │              ├──▶ البريد (Console dev / Anymail prod)
                                                        │              └──▶ Web Push (VAPID)
خارجي: Teams/Meet/Zoom (روابط فقط) · WhatsApp (روابط wa.me) · Bunny Stream (فيديو، إنتاج) · GitHub Actions/CDN (إعادة بناء الموقع)
```

---

## 3. المكوّنات والمسؤوليات

> **الوضع الفعلي (مراجعة 2026-12-16):** لا توجد واجهة باسم `MediaService` ولا مكتبة `itsdangerous`. الملفات في تطبيق `files`:
> `files/services.py` (`signed_url` و`_sign`) يتحقق من الصلاحية عبر `files/access.py`، ثم يعطي رابط Bunny برمز (Token Auth)
> في الإنتاج، أو رابطًا محليًا موقّعًا بـ`django.core.signing.TimestampSigner` في التطوير. مدة الرابط 10 دقائق (`LINK_TTL`).
> الخريطة الحالية للمكوّنات والتدفقات في [review/SYSTEM_DESIGN.md](review/SYSTEM_DESIGN.md)، والنشر والنسخ الاحتياطي في [runbook.md](runbook.md).

| المكوّن | التقنية | المسؤولية | لا يفعل |
|---|---|---|---|
| `apps/landing` | Astro SSG + React islands | صفحات عامة ثابتة من `/api/public` وقت البناء؛ جزر: التقديم، التواصل، متابعة الطلب | لا مصادقة، لا كوكيز |
| `apps/portal` | React 19 + Vite + TS + PWA | كل شاشات الأدوار (17، `docs/roles-matrix.md`)؛ إشعارات Push | لا منطق أعمال، لا حساب صلاحيات |
| `backend` | Django 6 + DRF | كل المنطق، الصلاحيات، الحالات، التدقيق، الملفات، الإشعارات، OpenAPI | لا HTML (إلا Admin وPDF) |
| Celery | Eager (dev) / Redis (prod) | إشعارات، إغلاق اختبارات، PDF، إعادة بناء الموقع (تحليل ملفات الاستيراد يجري داخل الطلب ما دامت الملفات صغيرة؛ يُنقل إلى مهمة إن تجاوز زمن الطلب حدًّا يقيسه اختبار الحمل — قرار 2026-10-25) | – |
| التخزين | `media/` (dev) / Bunny (prod) خلف واجهة `MediaService` | حفظ الملفات وإصدار روابط موقّعة | – |
| `packages/ui` | React + Tokens | مكوّنات الهوية (`06-design-system.md`) | – |
| `packages/api` | openapi-typescript | أنواع وClient مولَّدان من الخادم | – |

---

## 4. البيئات وقواعد التوافق SQLite ↔ PostgreSQL

| العنصر | التطوير (`settings/dev.py`) | الإنتاج (`settings/prod.py`) |
|---|---|---|
| قاعدة البيانات | SQLite `backend/db.sqlite3` (WAL، `foreign_keys=ON`) | PostgreSQL 16 (`DATABASE_URL`) |
| Celery | `task_always_eager=True` | Redis broker + Workers + Beat |
| Cache/Throttle | LocMem | Redis |
| البريد | Console (+ ملف `backend/sent-emails/`) | Anymail (Brevo/Resend/SMTP) |
| الملفات | `backend/media/` عبر `MediaService` بروابط موقّعة محليًا (`/media/signed/...`) | Bunny Storage خاص/عام + Bunny Stream |
| Push | مفاتيح VAPID تطويرية | VAPID إنتاجية |
| Static | Vite dev server | CDN |

**قواعد الالتزام بالمشترك (تُفرض بـ CI الذي يشغّل الاختبارات على المحرّكين):**
1. `models.JSONField` فقط (يعمل على SQLite JSON1 وPostgres JSONB)؛ لا `ArrayField`/`HStoreField`/`contrib.postgres` في الـ Models.
2. القيود: `UniqueConstraint`, `CheckConstraint`, فهارس عادية فقط؛ الفهارس الجزئية/GIN/`pg_trgm` تُضاف في Migration مشروطة `if schema_editor.connection.vendor == "postgresql"`.
3. البحث: `icontains` افتراضيًا؛ تحسين Postgres (trigram/FTS) خلف `if connection.vendor == "postgresql"` داخل Selector واحد.
4. `select_for_update` يُستخدم حيث يلزم (يعمل في Postgres، يتجاهله SQLite) — ولذلك كل عملية حرجة تعتمد أيضًا على قيد فريد أو تحقق حالة داخل `transaction.atomic`.
5. الزمن: تخزين UTC (`USE_TZ=True`)، العرض بـ `Africa/Khartoum`.
6. الأرقام العشرية: `DecimalField(max_digits=6, decimal_places=2)` (SQLite يخزّنها نصًا — Django يعالجها).
7. لا Triggers ولا Views في قاعدة البيانات؛ كل المنطق في Python.
8. Migrations قابلة للعكس وتُختبر على المحرّكين.

---

## 5. بنية الـ Backend

```
backend/
  config/            settings/{base,dev,prod,test}.py, urls.py, celery.py, asgi/wsgi
  core/              mixins (Timestamped, PublicId), audit, permissions (ScopedPermission), pagination, exceptions (problem+json), media (MediaService), state (StateMachine), i18n helpers
  organization/      College, Department, Program, SiteSettings, SystemSettings
  academic/          AcademicYear, Term, Course, CourseOffering, OfferingInstructor, Enrollment, DepartmentMembership
  accounts/          User, RoleAssignment, OTP, ActivationToken, RegistrationRequest, PasswordReset
  students/          StudentRecord, StudentImportBatch/Row, UniversityNumberSequence
  contacts/          Contact, ContactOTP, VisitorSession
  admissions/        AdmissionCycle, ProgramIntake, ApplicationFormTemplate, Application, ApplicationDocument, ApplicationStatusHistory, ApplicationMessage, ApplicationAssignment
  learning/          Lecture, LectureResource, Assignment, AssignmentLinkField, Submission, SubmissionVersion, SubmissionGrade
  exams/             Exam, Question, Choice, ExamAttempt, StudentAnswer, question_types/ (registry)
  results/           ResultImportBatch/Row, AcademicResult, ResultCorrection, GradingScale, ResultDisplaySettings, TermResultRelease
  live/              LiveSession
  student_affairs/   Regulation, RegulationAcknowledgement, StudentCase, StudentCaseEvent, ExamMisconductReport
  inquiries/         Inquiry, InquiryMessage, InquiryStatusHistory
  content/           Page, Announcement, News, Event, MediaAsset, Menu, Redirect
  notifications/     Notification, NotificationRecipient, PushSubscription, NotificationPreference, HRNotice, Outbox
  reports/           metrics (قراءات بنطاق `rbac.Scope`) + PDF (WeasyPrint)
  audit/             AuditLog
```

**الطبقات داخل كل تطبيق:** `models.py` (بيانات وقيود فقط) → `services.py` (عمليات الكتابة والانتقالات، داخل `transaction.atomic`، تكتب Audit وتطلق Events) → `serializers.py` → `views.py` (رقيقة: تحقق الصلاحية → استدعاء Service) → `tasks.py` → `tests/`. القراءة في `get_queryset` بنطاق `accounts/rbac.py` (`scope_for(...).filter(...)`)، والصلاحيات كلها في `accounts/rbac.py` (القدرات ونطاق القسم أو البرنامج)؛ لا طبقة `selectors.py` ولا `permissions.py` لكل تطبيق (مراجعة 2026-11-15).

**اتفاقيات:** كل Model يرث `Timestamped` (`created_at/updated_at`) و`PublicId` (`public_id` UUID للاستخدام في الروابط والـ API بدل الـ PK التسلسلي حيث تُعرض للخارج: الطلبات، الاستفسارات، الملفات). النصوص ثنائية اللغة بحقلين `name_ar`/`name_en` (الإنجليزية اختيارية وتعود للعربية). لا Soft delete عام؛ الكيانات التي تُحذف منطقيًا لها `status=archived`.

---

## 6. نموذج البيانات الموحّد (الحقول الأساسية)

الترميز: `→` FK، `⇄` 1:1، `[u]` فريد، `(idx)` فهرس.

طوبق مع الكود في 2026-11-22. ما تكرّر من قيمة الأب على الصف للسرعة (قسم المادة والطالب والعضوية = قسم برنامجها، وفصل النتيجة = فصل شعبتها) وما يجب أن يبقى داخل شعبة واحدة لا يقوله قيد في قاعدة البيانات: يحفظه الكود، ويثبته `manage.py check_data` (للقراءة فقط، `core/integrity.py`) على أي نسخة، الإنتاج منها.

### organization
- **College**: name_ar/en, code[u], is_active — سجل واحد الآن (الشعار في SiteSettings).
- **Department**: college→, name_ar/en, code[u per college], description, is_active.
- **Program**: department→(PROTECT), name_ar/en, code[u], degree {diploma|bachelor|honours|higher_diploma|master|phd}, levels_count 1–5, duration_terms (= 2 × levels_count)، total_credit_hours, description/outcomes/careers ar/en, annual_fee_sdg/usd, is_active.
- **SiteSettings** (singleton، في تطبيق `content`): institution names, contact, social, whatsapp_e164, seo defaults، logo/hero_image/share_image→MediaAsset، figures، office hours، staff intro.
- **SystemSettings** (singleton): student_registration_requires_approval, registration_requires_semester (افتراضي مفعّل), students_change_semester (افتراضي معطّل), applications_fallback_to_head_registrar, delegate_decisions_to_registrars, otp_ttl_minutes, otp_max_attempts, max_applications_per_cycle, grading_days_limit, upload_min_percent, planned_lectures_per_week, session_epoch (يزيد مع كل استعادة فيُخرج الجميع).

### academic
- **AcademicYear**: name "2026/2027"[u], starts_on, ends_on, is_current.
- **Term**: academic_year→, name_ar/en, order, starts_on, ends_on, is_current (واحد فقط)، status {planned|active|closed}.
- **Course**: program→ (المادة تنتمي إلى برنامج واحد — المالك 2026-11-13؛ الفارغ فقط لمواد أُدخلت قبل ذلك وتبقى مشتركة حتى تُعطى برنامجًا)، department→ (مشتق من البرنامج)، code, name_ar/en, credit_hours, default_level, default_term_order; [u (program, code)؛ وللمواد بلا برنامج u (department, code)]. موضع المادة في الخطة: المستوى 1–5 (سنة دراسية) والفصل الدراسي 1 أو 2 داخله (المالك 2026-11-05؛ لا فصل صيفي). **يُعرض ويُدخل برقمه في الخطة** 1–10 = (المستوى − 1) × 2 + الفصل: المستوى الأول فصلاه الأول والثاني، والثاني فصلاه الثالث والرابع… والخامس (الهندسة والطب) فصلاه التاسع والعاشر (المالك 2026-11-07)؛ `Program.levels_count` 1–5 و`duration_terms` = ضعفه دائمًا، و`Term.order` هو الفصل الدراسي نفسه (1 الأول، 2 الثاني)، فيسجّل Enrollment الجماعي مواد `default_term_order = term.order` لطلاب `semester = term.order` فقط.
- **CourseOffering**: public_id, course→, term→, section "A", capacity, ta_can_grade, ta_can_notify, status {draft|active|closed}; [u (course, term, section)].
- **OfferingInstructor**: offering→, user→, role {teacher|ta}; [u (offering, user)].
- **DepartmentMembership**: program→ (الأستاذ يُربط بالبرامج، متعدد لمتعدد، في أي قسم — المالك 2026-11-13)، department→ (مشتق من البرنامج)، user→, kind {teacher|ta}, added_by→; [u (program, user)؛ العضويات السابقة بلا برنامج: u (department, user)].
- **Enrollment**: offering→, student_record→, status {active|dropped|completed}, source {manual|bulk|auto}; [u (offering, student_record)].

### accounts
- **User** (AbstractUser): public_id, email[u] (يُحفظ بأحرف صغيرة في كل مسار)، full_name_ar/en, phone_e164, photo→StoredFile(null), is_active, must_change_password, last_seen, token_version، وصفحة الأستاذ العامة: public_profile, academic_title_ar/en, public_photo(_hidden), research_interests. لا حقل `role`.
- **Qualification**: user→, degree, field, institution, year, hidden. **StaffLink**: user→, label, url, public.
- **RoleAssignment**: user→, role (نص من `accounts.rbac.Role`، لا Group)، department→(null), program→(null؛ لرئيس البرنامج ومشرفه — المالك 2026-11-13), created_by→; [u (user, role) على مستوى الكلية؛ u (user, role, department)؛ u (user, role, program)] وCHECK أن نطاق كل دور يناسبه.
- **OneTimeCode**: purpose {register|password_reset|contact|email_change}, target (email/phone), code_hash, expires_at, attempts, used_at (idx purpose, target, created_at).
- **RegistrationRequest**: public_id, student_record→(null), email, otp→(null), verified_at, status {otp_pending|verified|pending_approval|approved|rejected}, moves_account (نقل حساب خريج ينتظر الاعتماد)، plan_semester (الفصل الذي اختاره الطالب من خطة برنامجه، يُطبَّق عند التفعيل أو الاعتماد)، decided_by→, decided_at, reason.
- **IdentityReport**: student_record→, account→(null), contact_email, note, status {open|upheld|dismissed}, decided_by→, decided_at, reason — بلاغ انتحال على حساب طالب (§8.1 بند 6).
- **ActivationToken**: user→, token_hash[u], expires_at, used_at.

### students
- **ProgramTrack**: program→ (CASCADE), name_ar/en؛ [u (program, name_ar)]. تخصصات داخل برنامج واحد (المالك 2026-12-23): `Program.tracks_from_semester` (2–10، فارغ = لا تخصصات) هو الفصل الذي تبدأ منه؛ `Course.tracks` (M2M، فارغة = لكل الطلاب، ولا تُملأ لمادة قبل ذلك الفصل)؛ `StudentRecord.track→` (PROTECT) تخصصه المعتمد و`track_wish→` رغبته. ما يدرسه الطالب = المواد العامة + مواد تخصصه (`academic.models.for_track`)، وعليه التسجيل الجماعي والتلقائي والخطة. القرار في `students/tracks.py`: الرغبة من الفصل السابق لبدء التخصص، والاعتماد لمن يملك `students.manage` (طالب أو مجموعة، الكل أو لا أحد)، ونقل الطالب إلى برنامج آخر يفرّغهما.
- **StudentRecord**: university_number[u], full_name_ar/en, program→, department→ (denormalized), level, semester (1|2، الفصل الدراسي داخل المستوى: يُحدَّد عند الإضافة والاستيراد — فارغًا = فصل Term الحالي — وعند التحويل من القبول يختاره المسجّل؛ والهجرة أعطت السجلات القائمة فصل Term الحالي)، semester_chosen_at (متى حُدِّد الفصل: باختيار الطالب أو بيد موظف؛ فارغ = لم يحدّده أحد فيُسأل الطالب)، semester_changed_term→ (Term الذي بدّل فيه الطالب فصله: مرة واحدة لكل Term)، status {active|suspended|graduated|withdrawn}, user⇄(null), email, phone_e164, birth_date, gender, nationality, national_id_hash, admitted_term→, notes. (idx program, level, status)
  ومعها `account_moved_to→(self, null)` و`account_moved_at`: سجل انتقل حسابه إلى سجل لاحق (الماجستير) مؤرشف، وعلامة الأرشفة هي وقت النقل.
  والطلب الذي أتى منه السجل على الجهة الأخرى: `Application.student_record⇄(null)`.
- **PromotionRun**: term→ (CASCADE), department_id (null = الكلية؛ رقم لا مفتاح لأن الدمج ينقل الأقسام)، run_by→(SET_NULL)، summary {promoted, kept, last_semester, moves}. ترفيع واحد لكل فصل لكل نطاق (`students/promotion.py`).
- **StudentImportBatch**: file, uploaded_by→, status {uploaded|validated|has_errors|committed|rejected}, summary JSON. **StudentImportRow**: batch→, row_no, raw JSON, normalized JSON, action {create|update|skip|error}, errors JSON.
- **UniversityNumberSequence**: college→, year, prefix, last_value; [u (college, year, prefix)].

### contacts
- **Contact**: email[u null], phone_e164[u null], name, email_verified_at, phone_verified_at.
- **VisitorSession**: contact→, token_hash[u], expires_at, ip.

### admissions
- **AdmissionCycle**: academic_year→, name, opens_at, closes_at, is_active.
- **ApplicationFormTemplate**: name, version, status {draft|published|retired}, schema JSON, created_by→; [u (name, version)].
- **ProgramIntake**: cycle→, program→, form_template→(null=الافتراضي), is_open, opens_at, closes_at, capacity, requirements_ar/en, required_documents JSON; [u (cycle, program)].
- **Application**: public_id, reference_no[u], contact→, intake→, form_template_version, answers JSON, status, assigned_registrar→(null), submitted_at, decided_by→, decided_at, decision_note, student_record⇄(null). (idx intake+status, contact)
- **ApplicationDocument**: application→, doc_type, file (خاص), status {pending|accepted|rejected}, note.
- **ApplicationStatusHistory**: application→, from_status, to_status, changed_by→(null=المتقدم), note, at — append-only.
- **ApplicationMessage**: application→, author→(null=المتقدم), channel {portal|email|whatsapp_note|internal}, body, sent_at.
- **ApplicationAssignment**: application→, registrar→, assigned_by→, at.

### learning
- **Lecture**: public_id, offering→(CASCADE), title_ar/en, description, order, type {theory|lab}, is_published, published_at, created_by→.
- **LectureView**: lecture→, student_record→, first_seen_at, last_seen_at, times; [u (lecture, student_record)].
- **LectureResource**: lecture→, kind {file|video|link|recording}, file→StoredFile(PROTECT) أو video→VideoAsset(PROTECT) أو url (CHECK: واحد فقط)، title, order.
- **Assignment**: offering→, lecture→(null), title, description, type, opens_at, due_at, late_until, late_policy {none|allow|penalty}, late_penalty_percent, max_grade, submission_types JSON, allowed_extensions JSON, max_file_size_mb, max_files, allow_resubmission, grading_mode {manual|rule|ai_assisted}, rubric JSON, status {draft|published|closed}.
- **AssignmentLinkField**: assignment→, label, required, url_pattern.
- **Submission**: assignment→, student_record→, current_version→, first_submitted_at, is_late; [u (assignment, student_record)].
- **SubmissionVersion**: submission→, version_no, content, files JSON, links JSON, submitted_at, is_late.
- **SubmissionGrade**: submission⇄, score, feedback, rubric_scores JSON, source {manual|rule|ai_suggested}, status {suggested|approved}, graded_by→, graded_at.

### exams
- **Exam**: public_id, offering→, title, description, opens_at, closes_at, duration_minutes, grace_seconds, pass_marks, max_attempts, result_visibility وshow_answers وresults_released (لا تُستعمل منذ 2026-12-26: لا يرى الطالب نتيجة الاختبار), allow_backtrack, shuffle_questions, shuffle_choices, status {draft|published|closed|archived}, reminder_sent_at, created_by→. الدرجة الكلية مجموع درجات الأسئلة (لا حقل).
- **Question**: exam→, order, type, text, marks, explanation, config JSON, is_required. **Choice**: question→, order, text, is_correct.
- **ExamAttempt**: exam→, student_record→, attempt_no, started_at, deadline_at, submitted_at, status {in_progress|submitted|auto_submitted|expired|invalidated}, score, passed, question_order JSON, choice_orders JSON, client_meta JSON, last_saved_at; [u (exam, student_record, attempt_no)؛ ومحاولة جارية واحدة لكل طالب في الاختبار].
- **StudentAnswer**: attempt→, question→, answer JSON, saved_at, is_correct, marks_awarded, needs_manual, graded_by→, graded_at; [u (attempt, question)].

### results
- **ResultImportBatch**: file, scope {college|department|program}, department→(null), program→(null), term→, uploaded_by→, status {uploaded|validated|has_errors|committed|published|unpublished|rejected}, detected_columns JSON, summary JSON. **ResultImportRow**: batch→, row_no, raw JSON, student_record→(null), offering→(null), normalized JSON, action, errors JSON.
- **AcademicResult**: student_record→, offering→, term→ (denorm), score, letter, grade_points, status {pass|fail|incomplete|withdrawn|absent}, is_published, published_at, published_by→, import_batch→, version; [u (student_record, offering)].
- **ResultCorrection**: result→, requested_by→, old JSON, new JSON, reason, status {pending|approved|rejected}, decided_by→, decided_at, decision_note.
- **المعدل والساعات** (يُحسبان عند الطلب، `results/services.py`): المعدل = Σ(النقاط × الساعات) ÷ Σ الساعات على «ناجح/راسب» فقط، مقرّبًا إلى 0.01 (ROUND_HALF_UP)، وفارغ بلا ساعات. **معدل الفصل** من صفوف فصله كلها. **المعدل التراكمي والساعات المكتسبة** (عند الطالب وفي كشف الدرجات وتقدّم الخطة): المادة المُعادة تُحسب مرة واحدة بآخر محاولة «ناجح/راسب» لها (الفصل الذي يبدأ آخرًا، ثم الصف الأحدث)؛ تُكتسب ساعاتها إن كانت تلك المحاولة «ناجح» (المالك 2026-12-16، L3-004).
- **GradingScale**: program⇄(null=افتراضي، واحد فقط), ranges JSON. **ResultDisplaySettings** (singleton): show_score/letter/points/gpa, history_open, notice_text. **TermResultRelease**: term→, program→(null), is_visible, released_by→ (وقت الإتاحة updated_at)؛ [u (term, program)؛ وللكلية u (term)].

### live
- **LiveSession**: public_id, scope {offering|cohort}, offering→(null), program→ و level (للـ cohort), title, provider {teams|meet|zoom|other}, join_url (مشفّر في الراحة), starts_at, ends_at, host→, status {scheduled|live|ended|cancelled}, recording_url. CHECK: نطاق واحد بالضبط.

### student_affairs
- **Regulation**: title, body, file, category, version, effective_from, requires_acknowledgement, status {draft|published|superseded}. **RegulationAcknowledgement**: regulation→, student_record→, at; [u].
- **StudentCase**: student_record→, kind {academic|exam_misconduct|conduct|welfare}, title, description, attachments JSON (خاص), decision, sanction, effective_from, effective_to, status {open|decided|closed}, published_to_student, opened_by→. **StudentCaseEvent**: case→, kind, note, by→, at.
- **MisconductReport**: offering→ (أي غش في المادة، لا الاختبار وحده)، attempt→(null), student_record→, reported_by→, evidence, status {new|converted|dismissed}, case→(null).

### inquiries
- **Inquiry**: public_id, reference_no[u], contact→, type {admission|registration|fees|programs|study|technical|general}, department→(null), subject, message, status {new|in_progress|waiting_for_user|resolved|closed}, assigned_to→, source, first_response_at, resolved_at. **InquiryMessage**: inquiry→, author→(null), channel, body, sent_at. **InquiryStatusHistory**.

### content
- **Page**: slug[u], title_ar/en, blocks JSON, seo JSON, status {draft|scheduled|published|archived}, publish_at, author→. **Announcement**: scope {university|college|department|program|track|offering}, scope_id, audience {public|students|staff|all_internal}, title, body, status, publish_at, expires_at, is_featured, is_pinned, cover→, attachments JSON. **News**: slug, title, body, cover, status, publish_at. **Event**: slug, title, description, starts_at, ends_at, location, cover, registration_url, status. **MediaAsset**: file (عام), alt_ar/en, width, height. **Menu/MenuItem**. **Redirect**: from_path[u], to_path. **DeletionRequest**: kind {announcement|notification|student|course|program}, object_id, targets JSON, preview JSON, department→/program→(null، لنطاق الطالب)، title, reason, state {pending|approved|rejected}, requested_by→, decided_by→, decision_note — طلب حذف لا يقرره صاحبه: الإعلان والإشعار لمدير النظام أو مشرفه، والسجلات (طالب، مادة، برنامج) لمدير النظام وحده (`docs/roles-matrix.md`). **StaffGroup**: name_ar/en, order, is_visible, holds_faculty (تصنيف واحد يضم هيئة التدريس تلقائيًا). **StaffEntry**: user⇄(null) أو name/title/photo→MediaAsset لشخص بلا حساب. **StaffPlacement**: entry→, group→, position_ar/en, order؛ [u (entry, group)].

### notifications
- **Notification**: sender→(null=النظام), kind {manual|system|hr_notice}, category, title, body, action_url, audience JSON, channels JSON. **NotificationRecipient**: notification→, user→, delivered_at, read_at; [u]. **PushSubscription**: user→, endpoint[u], p256dh, auth, user_agent, last_success_at. **NotificationPreference**: user→, category, inapp, push, email. **HRNotice**: teacher→, sent_by→, subject, body, requires_ack, acknowledged_at, notification→. **Outbox**: notification→(null), channel, to, subject, body, status, attempts, next_try_at, last_error.

### files
- **StoredFile**: public_id, purpose {lecture|submission|regulation|case|photo}, offering→(null), file (خاص؛ الاسم `purpose/سنة/شهر/uuid`)، name, size, mime, sha256, uploaded_by→. لا يُقرأ إلا برابط موقّع (§8.8).
- **VideoAsset**: public_id, offering→, title, provider {local|bunny}, provider_id (Bunny Stream)، file (ملف في المنطقة الخاصة حين لا Stream)، size, status {uploading|processing|ready|failed}, uploaded_by→.
- **DiscardedFile**: storage, name, discarded_at, due — ملف لم يعد يشير إليه صف، ينتظر `FILES_KEEP_DELETED_DAYS` قبل أن يغادر Bunny (`files/trash.py`).

### core
- **IdempotencyRecord**: user→, key, method, path, body_digest, status_code, response; [u (user, key)] — إعادة طلب الكتابة نفسه تعيد الجواب نفسه.

### audit
- **AuditLog**: actor→/department→/program→ (null، بلا قيد مفتاح: يبقى السجل بعد حذف من يشير إليه)، action, target_type, target_id, target_repr, old JSON, new JSON, ip, user_agent, at (idx target؛ actor+at؛ department+at؛ program+at). لا يُحذف أبدًا.

---

## 7. تصميم الـ API

| الجانب | القرار |
|---|---|
| المسارات | `/api/v1/...` (مصادق) و`/api/public/...` (عام، AllowAny، Cache-Control، Throttle)؛ `/api/visitor/...` (جلسة الزائر بعد OTP). |
| المصادقة | كوكيز HttpOnly `access` (15 دقيقة) + `refresh` (7 أيام، دوّار، Blacklist عند الخروج/الدوران)؛ `SameSite=Lax`؛ CSRF Header مزدوج (`X-CSRFToken`) على كل طلب مُعدِّل؛ الزائر: Bearer JWT قصير بنطاق `contact:{id}`. |
| `/api/v1/me` | يعيد المستخدم + الأدوار بنطاقاتها + قائمة الصلاحيات المسطّحة + الإعدادات المؤثرة على الواجهة. |
| الترقيم | `?page=&page_size=` (افتراضي 25، أقصى 100) للقوائم الإدارية؛ Cursor (`?cursor=`) للأسفل اللانهائي (الإشعارات، السجل). الاستجابة `{count, next, previous, results}`. |
| الفلترة/الفرز/البحث | `django-filter` معلَن لكل View؛ `?ordering=`؛ `?search=`. |
| الأخطاء | `application/problem+json` (RFC 9457): `{type, title, status, detail, errors:{field:[...]}, code}`؛ رسائل عربية/إنجليزية حسب `Accept-Language`. |
| الحالات | أفعال صريحة: `POST /applications/{id}/transition {to, note}`؛ الاستجابة تحمل `allowed_transitions`. |
| Idempotency | Header `Idempotency-Key` على: تسليم اختبار، إرسال طلب تقديم، اعتماد استيراد (الطلاب والنتائج)، إرسال إشعار. يُخزَّن 24 ساعة لكل مستخدم ومفتاح (`core.IdempotencyRecord`، `core/idempotency.py`): التكرار يعيد الرد الأول دون تنفيذ ثانٍ؛ المفتاح نفسه لطلب مختلف → 422؛ أثناء تنفيذ الأول → 409؛ فشل الأول لا يحفظ شيئًا. تسليم محاولة أُعيد فتحها بعد التسليم الأول → 409 (`stale`). طلب التقديم يحفظ رده بمفتاح الجهة + الطلب + المفتاح. |
| الحدود | Throttle: عام 240/دقيقة للمستخدم (صفحة البوابة نحو 10 طلبات، والاختبار يحفظ كل إجابة)، والزائر 30/دقيقة؛ OTP 5/ساعة للهدف و600/ساعة للـ IP (المعمل وشبكة الهاتف عنوان واحد، والحساب الواحد 3 طلبات)؛ بيانات تسجيل لا تطابق طالبًا 120/ساعة للـ IP؛ بلاغ الانتحال 20/ساعة للـ IP؛ login 60/دقيقة للـ IP (المعمل عنوان واحد؛ وقفل الحساب بعد 10 محاولات هو ما يوقف التخمين)، وملف CSRF وتجديد الجلسة 600/دقيقة للـ IP، وإعادة كتابة كلمة المرور داخل الجلسة 10/دقيقة للمستخدم؛ التواصل 5/ساعة؛ Autosave 30/دقيقة للمحاولة. |
| الملفات | الرفع عبر `POST /files` (multipart، تحقق نوع/حجم) يعيد `file_id`؛ الوصول عبر `GET /files/{id}/url` يعيد رابطًا موقّعًا (10 دقائق) بعد تحقق الصلاحية. الفيديو: `POST /videos/upload-ticket` (Bunny Stream TUS في الإنتاج؛ رفع محلي في التطوير). |
| الإصدار والتوثيق | drf-spectacular → `/api/schema` + Swagger UI في التطوير؛ `packages/api` يولَّد منه في CI. |
| الحقول ثنائية اللغة | تُرسل الحقول كلها (`name_ar`, `name_en`) + حقل مشتق `name` حسب اللغة. |
| الزمن | ISO-8601 بـ UTC؛ الخادم يرسل `server_time` في استجابات الاختبار. |

---

## 8. التدفقات الرئيسية

### 8.1 تسجيل طالب حالي
1. `POST /api/public/registration/start {university_number, full_name, program, email}` → مطابقة السجل بالرقم الجامعي — كيفما كُتب: بأرقام عربية أو فارسية، بمسافات أو بعلامات اتجاه غير مرئية (`core.text.clean_number`، وكذلك عند الدخول بالرقم وعند الاستيراد والإضافة؛ الإنتاج 2026-12-08: كل طالب حاول التسجيل من هاتفه سمع «الرقم ليس في السجلات») — والتخصص (رمز البرنامج من القائمة المنسدلة) والاسم عربيًا أو إنجليزيًا كما في السجل (المالك، 2026-11-07؛ هذه بيانات عامة والبريد يُثبت ملكية العنوان فقط) — **الخطأ يُسمّى فورًا على حقله** (المالك، 2026-12-06: الرسالة الموحّدة كانت تترك الطالب ينتظر رمزًا لم يُرسل، فلا يكتشف خطأ الرقم أو الاسم): 400 `unknown_number` (الرقم ليس في السجلات) ثم `program_mismatch` ثم `name_mismatch`، و`record_closed` لسجل غير منتظم أو مؤرشف؛ ولا يُنشأ طلب ولا يُرسل بريد إلا عند المطابقة. مطابقة الاسم تتجاهل المسافات مع الهمزات والتاء المربوطة والألف المقصورة والتشكيل («عبد الله» = «عبدالله»). وإن طابقت سجلًا له حساب فـ 409 `already_registered` (أو `pending_approval` إن كان الحساب ينتظر الاعتماد — غالبًا حساب الطالب نفسه). قائمة التخصصات من `GET /api/public/registration/programs`: المفتوحة وكل برنامج له طلاب في السجل ولو كان موقوفًا → إنشاء `RegistrationRequest(otp_pending)` + `OTP(email)` → بريد.
2. `POST .../verify {request_id, code}` → تحقق (5 محاولات، 10 دقائق).
3. `POST .../complete {password}` → إنشاء `User` مرتبط بـ `StudentRecord`؛ إن كان `student_registration_requires_approval` → `pending_approval` (إشعار لمدير/مشرف القسم ومسؤول المسجلين) وإلا `active`.
   - **انتقال حساب الخريج** (المالك، 2026-11-08؛ مراجعة 2026-11-08): الماجستير مرحلة جديدة في سجل جديد برقم جامعي جديد يُضاف يدويًا (الرقم لا يتكرر). إن كان البريد المُثبت بالرمز بريدَ حساب قائم سجلُّه **متخرج أو منسحب** وبالاسم نفسه، فذلك الحساب **ينتقل** إلى السجل الجديد بدل حساب ثانٍ. تُعيَّن كلمة المرور الجديدة فورًا (البريد مُثبت) وتُلغى الجلسات الأخرى. **النقل يخضع لقاعدة الاعتماد نفسها**: بريد غير البريد الرسمي للسجل الجديد → `pending_approval` و`RegistrationRequest.moves_account` (بطاقة «نقل حساب خريج» لدى القسم؛ الاعتماد ينقل والرفض يُبقي الحساب على سجله، ولا يُحذف). البريد الرسمي → `{"status": "moved"}` مع إشعار للقسم؛ والنقل المعلّق يرد `{"status": "move_pending"}` (الحساب يعمل في الأثناء على سجله السابق). **مراجعة 2026-11-10 (R57–R62):** طلب تسجيل آخر على السجل نفسه يُرفض عند الإكمال أيضًا (409 `pending_approval`) ولو اكتمل تحققه قبل أن يصير النقل معلّقًا؛ للحساب طلب نقل واحد في وقت واحد (409 `move_pending`)؛ بطاقة صار لسجلها حساب آخر لا تُعتمد (409 `stale`) وتُغلق بالرفض بلا بريد؛ إيقاف الحساب ببلاغ انتحال يغلق طلب نقله المعلّق؛ والرفض يرسل بريد «لم يُعتمد نقل حسابك» لا بريد الحساب الجديد. عند النقل يُفصل السجل القديم ويُعلَّم `account_moved_to` و`account_moved_at` (وقت النقل هو علامة الأرشفة، فلا تسقط بحذف السجل الجديد) فيُؤرشف: لا يُعرض عليه حساب أبدًا ولو صُحّحت حالته إلى منتظم. تدقيق `registration.account_moved` (و`registration.move_requested`). حساب معطّل → 409 `account_disabled`؛ سجل قديم منتظم أو اسم مختلف أو حساب موظف → 409 `email_taken`.
4. الاعتماد: `POST /api/v1/registration-requests/{id}/decide {approve|reject, reason}` → تفعيل + إشعار الطالب.
5. حساب واحد لكل سجل (قيد 1:1)، وكل خطوة في Audit.
   - **الفصل الدراسي** (المالك، 2026-12-06؛ `students/placement.py`): قوائم الكلية بلا مستويات. `GET /api/public/registration/options` → `{requires_semester}`، وقائمة البرامج تحمل `levels_count`. حين يكون `registration_requires_semester` مفعّلًا والسجل لم يُحدَّد فصله (`semester_chosen_at` فارغ) تطلب `start` الحقل `semester` (رقم الفصل في خطة البرنامج 1…2×المستويات): 400 على الحقل `semester` بالرموز `semester_required` ثم `semester_invalid` (خارج خطة البرنامج). كل فصول الخطة تُقبل أيًّا كان Term الحالي (المالك، 2026-12-07: كان الاختيار مقصورًا على فصول Term الحالي فلا تُتاح إلا الفردية)؛ من اختار فصلًا لا يدرّسه Term الحالي يوضع في مكانه بلا مواد حتى يُسجَّل حين يُدرَّس. يُحفظ في `RegistrationRequest.plan_semester` ولا يُطبَّق إلا حين يصير الحساب للطالب: عند `complete` إن فُعِّل فورًا، وعند الاعتماد إن كان معلّقًا (وكذا نقل حساب الخريج)؛ الرفض لا يغيّر شيئًا. التطبيق يضع `level` و`semester` في السجل ثم **تتبعه مواد Term الحالي**: يُسجَّل في المقررات المفتوحة لبرنامجه (ومقررات القسم بلا برنامج) بمستواه وفصله (`Enrollment.source=auto`)، ويُسحب من تسجيلات `bulk`/`auto` لمستوى أو فصل آخر ما لم يكن له فيها تسليم أو محاولة اختبار أو نتيجة؛ التسجيل اليدوي لا يُمسّ. تدقيق `students.semester_chosen`.
   - **الحساب القائم**: `GET /api/v1/me` → `student.semester_asked` و`semester_changeable` و`levels_count`. `POST /api/v1/me/semester {semester}` (الطالب صاحب السجل فقط): أول مرة حين يُسأل (نافذة لا تُغلق في كل صفحات البوابة)، وبعدها تبديل إن كان `students_change_semester` مفعّلًا ولم يبدّل في Term الحالي — تدقيق `students.semester_changed` وإشعار لمعتمدي القسم؛ وإلا 409 `semester_locked`. حساب بلا سجل طالب → 409 `not_a_student`. ما حدّده موظف (إضافة يدوية، تحويل من القبول، تعديل المستوى أو الفصل) يُعلَّم محدَّدًا فلا يُسأل الطالب؛ الاستيراد يتركه فارغًا.
6. **الانتحال** (المالك، 2026-11-07): إن أُنشئ الحساب ببريد غير البريد الرسمي في السجل يصل تنبيه إلى البريد الرسمي (البريد المستخدم مقنَّع). صاحب السجل يبلّغ من صفحة التسجيل: `POST /api/public/registration/report {university_number, full_name, program, email, note}` → `IdentityReport(open)` + إشعار لمعتمدي القسم. يقرّر حاملو `registration.approve` في نطاق القسم من «طلبات التسجيل»: `POST /api/v1/identity-reports/{id}/decide {uphold, reason}` — الإيقاف يعطّل الحساب (لا يحذفه) ويسحب دور الطالب ويُبطل جلساته ويفكّه عن السجل فيسجّل صاحبه من جديد، ويغلق طلب تسجيله إن كان معلّقًا (ولا يُعتمد طلب لم يعد بريده بريدَ الحساب المرتبط)، ويحسم بقية بلاغات الحساب نفسه مع بريد وسجل تدقيق لكلٍّ منها؛ الرفض بسبب. بريد للمبلّغ بالقرار، وكل ذلك في Audit.

### 8.2 الدخول والتجديد
`POST /auth/login` (throttle، `django-axes`-like قفل مؤقت بعد 10 فشل) → كوكيز؛ `POST /auth/refresh` يدوّر ويُبطل القديم؛ `POST /auth/logout` يُبطل ويحذف؛ Silent refresh في الواجهة على 401 مرة واحدة.

### 8.3 التقديم
Visitor → `POST /api/public/contacts/otp` → جلسة زائر → `POST /api/visitor/applications` (draft من قالب الـ Intake) → رفع مستندات → `transition submitted` (Idempotent، يولّد `reference_no`، يوجّه لمسجلي القسم أو مسؤولهم، إشعار) → المسجل: تولّي/مراجعة/طلب مستندات/مراسلة → `eligible` → القرار (مسؤول المسجلين أو مفوَّض) → `accepted` → `register_applicant` (StudentRecord + رقم جامعي + ActivationToken + بريد) → المتقدم يفعّل → `activated`.

### 8.4 النتائج
رفع الملف (نطاق) → Task: قراءة الأعمدة (قاموس عربي/إنجليزي)، مطابقة الطالب بالرقم الجامعي، المقرر بالرمز → Offering في Term الدفعة → تحقق القيم والتكرار → `validated|has_errors` + معاينة → `commit` (Idempotent، atomic بدفعات) → `publish` (إشعار الطلاب) — التعديل عبر `ResultCorrection` بموافقة أمين الشؤون العلمية.

### 8.5 الاختبار
`POST /exams/{id}/attempts` (تحقق نافذة/Enrollment/محاولات) → `started_at/deadline_at` من الخادم → الواجهة تعرض العداد بالفرق → `PUT /attempts/{id}/answers/{qid}` upsert (تُرفض بعد `deadline+grace`) → `POST /attempts/{id}/submit` (Idempotent) → تصحيح آلي فوري؛ Beat كل دقيقة يُغلق المتأخر؛ `needs_manual` للأستاذ.

### 8.6 الإشعارات
Service يطلق `Event(kind, payload)` → Task `fan_out`: حساب المستلمين من `audience` (وفق نطاق المرسل المسموح) → `NotificationRecipient` لكل مستخدم → لكل قناة مفعّلة في التفضيلات: In-app فوري، Push عبر `pywebpush` (حذف الاشتراك عند 404/410)، Email عبر Outbox بإعادة محاولة. الواجهة: Polling 60 ثانية + Service Worker يعرض Push ويُبطل الاستعلام.

### 8.7 نشر المحتوى → الموقع العام
`publish` في `content` → Task `trigger_site_rebuild` (Debounce 30 ثانية — قرار 2026-11-02) → Deploy hook للمنصة الثابتة → البناء يقرأ `/api/public/*` (Cache-Control قصير) → نشر. زر يدوي "إعادة بناء" لمدير الموقع.

### 8.8 الوصول للملفات
`files.services.signed_url(user, file)` (كان اسمه في الخطة `MediaService.sign`): تحقق الصلاحية (`files/access.py`) → في التطوير رابط موقّع محلي (`django.core.signing`، 10 دقائق) تخدمه View؛ في الإنتاج Bunny Token Auth. لا يُعاد أي مسار خام.

---

## 9. الأمن (التهديد → الضابط)

| التهديد | الضابط |
|---|---|
| تصعيد صلاحيات عبر الـ API | `ScopedPermission` إلزامي على كل View (اختبار يفشل إن غاب)؛ لا حقل `role` قابل للكتابة؛ `RoleAssignment` من أدوار محددة فقط |
| IDOR | `for_user()` في كل Selector + `has_object_permission`؛ `public_id` UUID للكيانات المعروضة للزوار |
| Mass assignment | Serializers بحقول صريحة؛ الدرجات والحالات لا تُكتب إلا عبر Services |
| Brute force / OTP | Throttle + قفل مؤقت + OTP مُجزّأ (hash) بمحاولات محدودة |
| CSRF | كوكيز Lax + Header CSRF على الطلبات المُعدِّلة + `Origin` check |
| XSS | React يهرّب؛ المحتوى الغني (إعلانات/صفحات) يُطهَّر بـ `nh3` في الخادم وقائمة سماح؛ CSP صارمة |
| رفع ملفات خبيثة | امتداد + MIME بالتوقيع + حجم + فحص ZIP + منطقة خاصة + `Content-Disposition: attachment` |
| تسريب PII | حد أدنى من الحقول في كل Serializer؛ `national_id_hash` بدل الرقم؛ Audit للقراءات الحساسة (تصدير) |
| الجلسات | Blacklist للـ refresh؛ خروج من كل الأجهزة يزيد `token_version` |
| الأسرار | `.env` خارج Git؛ `SECRET_KEY` بلا افتراضي في الإنتاج (يفشل التشغيل) |
| الاعتماد على وقت العميل | كل مواعيد الاختبارات/التسليم من الخادم |
| Enumeration | رسائل موحّدة في التسجيل/الاستعادة/OTP |
| Headers | HSTS, CSP, X-Content-Type-Options, Referrer-Policy, Permissions-Policy |

---

## 10. الأداء والتوسع

- كل Endpoint قائمة: `select_related/prefetch_related` إلزامية، واختبار `assertNumQueries` للقوائم الرئيسية.
- Cache: `/api/public/*` (5 دقائق + إبطال عند النشر)، `/me` (60 ثانية)، إحصاءات اللوحات (5 دقائق).
- الاختبارات المتزامنة: Autosave مُجمَّع كل 10–15 ثانية، فهارس `(attempt, question)`، Beat للإغلاق، Throttle لكل محاولة.
- الاستيراد: بدفعات 500 صف داخل Task؛ التقارير الثقيلة تُحسب في Task وتُخزَّن.
- الإنتاج: gunicorn `gthread` 4×4 أو uvicorn، Postgres مع PgBouncer عند > 20 اتصالًا، Redis، CDN للواجهتين والوسائط.

---

## 11. الاختبارات

| المستوى | الأداة | التغطية الدنيا |
|---|---|---|
| مصفوفة الصلاحيات | pytest + جدول `endpoint × role × scope` | 100% من الـ Endpoints (اختبار يفشل عند إضافة Endpoint بلا صف) |
| Services والحالات | pytest | كل انتقال مسموح/ممنوع |
| API contract | Schemathesis على OpenAPI | كل المسارات |
| الواجهة | Vitest + Testing Library؛ Playwright للتدفقات الحرجة (تسجيل، اختبار، تقديم) | – |
| الأداء | k6 لسيناريو 500 طالب في اختبار | قبل إطلاق Exams |
| المحرّكان | CI matrix: SQLite + Postgres | كل الاختبارات |

---

## 12. المراقبة والنسخ والنشر (إنتاج)

> **الواقع منذ أكتوبر 2026:** الإنتاج على خادم خاص (VPS) خلف Caddy، بخدمات systemd، ونشر تلقائي لكل commit على `main` نجح CI له، ونسخ احتياطي يومي مشفّر — التفاصيل والأوامر في [runbook.md](runbook.md). الفقرة التالية هي الخطة الأصلية (Render وCloudflare) وتبقى مرجعًا إن تغيّر المضيف.

**النسخ والاستعادة من البوابة (2026-11-14):** «إعدادات النظام ← النسخ الاحتياطية» تنزّل نسخة كاملة في ملف مشفّر بكلمة سر (`core.backups.package`)، وتستعيد نسخة فوق المنصة (`core.restore`): فحص، ثم إغلاق للصيانة (`core.maintenance`، `/api` يجيب 503)، ثم نسخة من الحاضر، ثم القاعدة كلها أو لا شيء، ثم الملفات بالتبديل، ثم الترحيلات، ثم إنهاء كل الجلسات. قفل واحد للنسخ اليومي والنسخ من البوابة والاستعادة؛ وفشل ما بعد القاعدة يعيد الحاضر أو يُبقي المنصة مغلقة (مراجعة 2026-11-15). التفاصيل في `runbook.md`.

Sentry (API + الواجهة)، Logging JSON، Uptime، نسخ Postgres يومية + `pg_dump` أسبوعي مشفّر إلى Bunny + اختبار استعادة ربع سنوي، Runbook. النشر: Render (Web + Worker + Beat + Redis + Postgres) أو مكافئ، Cloudflare Pages للواجهتين، Cloudflare أمام الـ API (WAF/Rate). كل ذلك خارج نطاق التطوير الحالي.

---

## 13. هيكل المستودع

```
emarate-edu-platform/
  backend/                 Django (§5)
  apps/portal/             React PWA
  apps/landing/            Astro
  packages/ui/             مكوّنات + tokens
  packages/api/            OpenAPI client
  packages/config/         إعدادات مشتركة
  scripts/dev.sh           تشغيل الكل محليًا (SQLite)
  docs/                    هذه المستندات
  .github/workflows/       CI (SQLite + Postgres matrix)
  pnpm-workspace.yaml, package.json, pyproject.toml (ruff/black/pytest config)
```
